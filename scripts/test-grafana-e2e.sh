#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fixture_dir="$repo_root/tests/fixtures/grafana"
compose_file="$fixture_dir/docker-compose.yaml"
scratch="$(mktemp -d "$repo_root/.grafana-e2e.XXXXXX")"
project="incidentlens-grafana-${BASHPID}-${RANDOM}"
env_file="$scratch/compose.env"
logs_file="$scratch/compose.log"
compose=(docker compose -p "$project" -f "$compose_file" --env-file "$env_file")

# The browser fixture requires one isolated identity set for every selected spec.
# Generate it per run so the dedicated Grafana stack uses the same quota isolation
# as the general E2E runner without changing production rate-limit settings.
new_token() {
  local role="$1"
  printf 'grafana_%s_%s' "$role" "$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
}
run_nonce="$(od -An -N8 -tx1 /dev/urandom | tr -d ' \n')"
token_map=()
role_token_map=()
identities=()
grafana_owner_slug=""
for spec in grafana grafana-states grafana-outage; do
  owner_token="$(new_token owner)"
  secondary_token="$(new_token secondary)"
  viewer_token="$(new_token viewer)"
  responder_token="$(new_token responder)"
  owner_slug="e2e-${run_nonce}-${spec}-owner"
  secondary_slug="e2e-${run_nonce}-${spec}-secondary"
  token_map+=("$owner_token:$owner_slug" "$secondary_token:$secondary_slug")
  role_token_map+=("$viewer_token:$owner_slug:viewer" "$responder_token:$owner_slug:responder")
  identities+=("$spec|$owner_token|$owner_slug|$secondary_token|$secondary_slug|$viewer_token|$responder_token")
  if [[ "$spec" == grafana ]]; then grafana_owner_slug="$owner_slug"; fi
done
printf -v DEV_WORKSPACE_TOKENS '%s,' "${token_map[@]}"
export DEV_WORKSPACE_TOKENS="${DEV_WORKSPACE_TOKENS%,}"
printf -v DEV_WORKSPACE_ROLE_TOKENS '%s,' "${role_token_map[@]}"
export DEV_WORKSPACE_ROLE_TOKENS="${DEV_WORKSPACE_ROLE_TOKENS%,}"
printf -v E2E_SPEC_IDENTITIES '%s;' "${identities[@]}"
export E2E_SPEC_IDENTITIES="${E2E_SPEC_IDENTITIES%;}"
printf -v GRAFANA_WORKSPACE_DASHBOARDS '{"%s":["payments_42","incidentlens_api"]}' "$grafana_owner_slug"
export GRAFANA_WORKSPACE_DASHBOARDS

printf 'GRAFANA_TEST_TOKEN=bootstrap-placeholder\nGRAFANA_ALLOWED_CIDRS=127.0.0.1/32\n' > "$env_file"
chmod 600 "$env_file"

cleanup() {
  status=$?
  if (( status != 0 )); then
    timeout --signal=TERM --kill-after=5s 20s "${compose[@]}" ps --all > "$scratch/compose-ps.txt" 2>&1 || true
    timeout --signal=TERM --kill-after=5s 20s "${compose[@]}" logs --no-color api e2e > "$logs_file" 2>&1 || true
    tail -n 80 "$logs_file" >&2
    failure_dir="${TMPDIR:-/tmp}/incidentlens-grafana-e2e-failures/$project"
    mkdir -p "$failure_dir"
    cp "$logs_file" "$scratch/compose-ps.txt" "$failure_dir/"
    printf 'Grafana E2E failure diagnostics: %s\n' "$failure_dir" >&2
  fi
  timeout --signal=TERM --kill-after=5s 60s "${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$scratch"
  exit "$status"
}
trap cleanup EXIT

timeout --signal=TERM --kill-after=5s 180s "${compose[@]}" up -d --wait --wait-timeout 90 db grafana
network_file="$scratch/networks.json"
timeout --signal=TERM --kill-after=5s 15s docker network inspect \
  "${project}_base" "${project}_e2e" > "$network_file"
python3 - "$project" "$network_file" "$scratch/allowed-cidrs" <<'PY'
import ipaddress
import json
import pathlib
import sys

project, network_file, output_file = sys.argv[1:]
expected = {
    f"{project}_base": "base",
    f"{project}_e2e": "e2e",
}
networks = json.loads(pathlib.Path(network_file).read_text(encoding="utf-8"))
if {network.get("Name") for network in networks} != set(expected):
    raise SystemExit("Compose-created networks do not match this test project")

subnets = []
for network in networks:
    labels = network.get("Labels") or {}
    name = network["Name"]
    if (
        labels.get("com.docker.compose.project") != project
        or labels.get("com.docker.compose.network") != expected[name]
    ):
        raise SystemExit("Refusing a network not owned by this Compose project")
    configs = (network.get("IPAM") or {}).get("Config") or []
    if len(configs) != 1 or not configs[0].get("Subnet"):
        raise SystemExit("Expected one Compose-assigned subnet per test network")
    subnet = ipaddress.ip_network(configs[0]["Subnet"], strict=True)
    if subnet.version != 4 or not subnet.is_private or not 16 <= subnet.prefixlen <= 30:
        raise SystemExit("Compose-assigned test subnet is outside the permitted private range")
    subnets.append(subnet)

if subnets[0].overlaps(subnets[1]):
    raise SystemExit("Compose base and E2E subnets overlap")
pathlib.Path(output_file).write_text(",".join(map(str, subnets)) + "\n", encoding="ascii")
PY
read -r GRAFANA_ALLOWED_CIDRS < "$scratch/allowed-cidrs"
export GRAFANA_ALLOWED_CIDRS
published_grafana="$(timeout --signal=TERM --kill-after=5s 15s "${compose[@]}" port grafana 3000)"
published_db="$(timeout --signal=TERM --kill-after=5s 15s "${compose[@]}" port db 5432)"
if [[ ! "$published_grafana" =~ ^127\.0\.0\.1:[0-9]+$ || ! "$published_db" =~ ^127\.0\.0\.1:[0-9]+$ ]]; then
  printf 'Grafana/PostgreSQL test ports must be dynamically allocated on loopback; got %s and %s\n' \
    "$published_grafana" "$published_db" >&2
  exit 1
fi
export GRAFANA_HOST_PORT="${published_grafana##*:}"
export GRAFANA_DB_HOST_PORT="${published_db##*:}"
printf 'Grafana host port: %s; PostgreSQL host port: %s; Compose project: %s\n' \
  "$GRAFANA_HOST_PORT" "$GRAFANA_DB_HOST_PORT" "$project"
python3 "$fixture_dir/bootstrap_token.py" "$env_file"
timeout --signal=TERM --kill-after=10s 600s "${compose[@]}" \
  up -d --build --wait --wait-timeout 180 api frontend
TEST_DATABASE_URL="postgresql+asyncpg://incidentlens:incidentlens@127.0.0.1:${GRAFANA_DB_HOST_PORT}/incidentlens" \
  PYTHONPATH="$repo_root/backend" \
  timeout --signal=TERM --kill-after=10s 300s uv run pytest "$repo_root/tests/integration/test_role_authorization.py" -q
# The integration suite truncates shared tables between tests. Start the worker only
# after that suite so it cannot claim a queued investigation during a table reset.
timeout --signal=TERM --kill-after=10s 600s "${compose[@]}" \
  up -d --build --wait --wait-timeout 180 worker
run_browser_spec() {
  local spec="$1"
  shift
  timeout --signal=TERM --kill-after=10s 300s "${compose[@]}" run --rm --no-deps --build e2e \
    sh -c '
      spec="$1"
      shift
      for endpoint in "$@"; do
        attempts=0
        until curl -fsS "$endpoint" >/dev/null; do
          attempts=$((attempts + 1))
          if [ "$attempts" -ge 60 ]; then
            printf "E2E dependency did not become ready: %s\n" "$endpoint" >&2
            exit 1
          fi
          sleep 1
        done
      done
      exec pnpm exec playwright test "$spec" --workers=1
    ' run-grafana-e2e "$spec" "$@"
}
run_browser_spec e2e/grafana.spec.ts \
  http://frontend:5173 http://api:8000/readyz http://grafana:3000/api/health
timeout --signal=TERM --kill-after=10s 30s "${compose[@]}" stop api
run_browser_spec e2e/grafana-states.spec.ts \
  http://prometheus:9090/-/ready http://grafana:3000/api/health
timeout --signal=TERM --kill-after=10s 30s "${compose[@]}" stop prometheus
run_browser_spec e2e/grafana-outage.spec.ts http://grafana:3000/api/health
