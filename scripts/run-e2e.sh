#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose=(docker compose -f "$repo_root/compose.yaml" -f "$repo_root/compose.e2e.yaml" --profile e2e)
project_prefix="${INCIDENTLENS_E2E_PROJECT:-incidentlens-e2e${CI:+-ci}}"
if [[ ! "$project_prefix" =~ ^[a-z0-9][a-z0-9_-]{0,23}$ ]]; then
  echo "Invalid INCIDENTLENS_E2E_PROJECT prefix; use 1-24 lowercase letters, digits, underscores, or hyphens" >&2
  exit 2
fi
run_id="${project_prefix}-${BASHPID}-${RANDOM}"
artifacts_root="${INCIDENTLENS_E2E_ARTIFACTS_DIR:-${TMPDIR:-/tmp}/incidentlens-e2e-artifacts-$run_id}"
artifacts_root="$(python3 - "$repo_root" "$artifacts_root" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
artifacts = Path(sys.argv[2]).expanduser().resolve()
try:
    artifacts.relative_to(root)
except ValueError:
    print(artifacts)
else:
    raise SystemExit("INCIDENTLENS_E2E_ARTIFACTS_DIR must be outside the repository")
PY
)"
mkdir -p "$artifacts_root"
export COMPOSE_PROJECT_NAME="$run_id"
export INCIDENTLENS_E2E_ARTIFACTS_DIR="$artifacts_root"
export PLAYWRIGHT_OUTPUT_DIR="/artifacts/playwright"
export PLAYWRIGHT_JSON_OUTPUT_FILE="/artifacts/results.json"
export VITE_API_BASE_URL="http://api:8000"
unset INCIDENTLENS_E2E_SUBNET

specs=("$repo_root"/frontend/e2e/*.spec.ts)
if [[ "${RUN_GRAFANA_E2E:-0}" != "1" ]]; then
  filtered=()
  for spec in "${specs[@]}"; do
    [[ "$spec" == */grafana.spec.ts ]] || filtered+=("$spec")
  done
  specs=("${filtered[@]}")
fi
# The demo scenarios run only in scripts/demo.sh test, which starts their
# required Prometheus/Loki/workload services. Keep them out of this general API
# stack and do not provision unused per-spec identities for them.
filtered=()
for spec in "${specs[@]}"; do
  [[ "$spec" == */demo*.spec.ts ]] || filtered+=("$spec")
done
specs=("${filtered[@]}")
if ((${#specs[@]} == 0)); then
  echo "No Playwright specs selected" >&2
  exit 2
fi

token_map=()
role_token_map=()
identities=()
declare -A seen_slugs=()
for spec in "${specs[@]}"; do
  name="$(basename "$spec" .spec.ts)"
  workspace_run_id="${run_id//_/-}"
  owner_token="e2e_owner_$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
  secondary_token="e2e_secondary_$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
  viewer_token="e2e_viewer_$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
  responder_token="e2e_responder_$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
  owner_slug="e2e-${workspace_run_id:0:18}-${name}-owner"
  secondary_slug="e2e-${workspace_run_id:0:18}-${name}-secondary"
  for slug in "$owner_slug" "$secondary_slug"; do
    if ((${#slug} > 80)); then
      echo "Generated workspace slug exceeds 80 characters: $slug" >&2
      exit 2
    fi
    if [[ -n "${seen_slugs[$slug]:-}" ]]; then
      echo "Duplicate E2E workspace slug generated: $slug" >&2
      exit 2
    fi
    seen_slugs[$slug]=1
  done
  token_map+=("$owner_token:$owner_slug" "$secondary_token:$secondary_slug")
  role_token_map+=("$viewer_token:$owner_slug:viewer" "$responder_token:$owner_slug:responder")
  identities+=("$name|$owner_token|$owner_slug|$secondary_token|$secondary_slug|$viewer_token|$responder_token")
done
printf -v DEV_WORKSPACE_TOKENS '%s,' "${token_map[@]}"
export DEV_WORKSPACE_TOKENS="${DEV_WORKSPACE_TOKENS%,}"
printf -v DEV_WORKSPACE_ROLE_TOKENS '%s,' "${role_token_map[@]}"
export DEV_WORKSPACE_ROLE_TOKENS="${DEV_WORKSPACE_ROLE_TOKENS%,}"
printf -v E2E_SPEC_IDENTITIES '%s;' "${identities[@]}"
export E2E_SPEC_IDENTITIES="${E2E_SPEC_IDENTITIES%;}"

cleanup() {
  local status=$?
  trap - EXIT
  if ((status != 0)); then
    timeout --signal=TERM --kill-after=5s 20s "${compose[@]}" logs --no-color > "$artifacts_root/compose.log" 2>&1 || true
  fi
  local cleanup_status=0
  if timeout --signal=TERM --kill-after=5s 45s "${compose[@]}" down --remove-orphans --volumes > "$artifacts_root/cleanup-compose.log" 2>&1; then
    :
  else
    cleanup_status=$?
    echo "Compose cleanup failed for owned project $run_id (exit $cleanup_status); see $artifacts_root/cleanup-compose.log" >&2
  fi
  if ((status == 0 && cleanup_status != 0)); then exit "$cleanup_status"; fi
  exit "$status"
}
trap cleanup EXIT

# Start only services that do not need the embedding CIDR so Compose creates its
# ordinary project network. Read that assigned CIDR, validate it, then configure
# the API and worker with precisely that network range for SSRF allowlisting.
timeout --signal=TERM --kill-after=5s 180s "${compose[@]}" up -d db embedding
default_network="${run_id}_default"
if ! cidr="$(timeout --signal=TERM --kill-after=5s 10s docker network inspect -f '{{(index .IPAM.Config 0).Subnet}}' "$default_network")"; then
  echo "CIDR inspection failed for Compose-owned network $default_network" >&2
  exit 1
fi
python3 - "$cidr" <<'PY'
import ipaddress
import sys

try:
    network = ipaddress.ip_network(sys.argv[1], strict=True)
except (ValueError, IndexError) as error:
    raise SystemExit(f"Invalid Compose-assigned E2E network CIDR: {error}")
if not isinstance(network, ipaddress.IPv4Network):
    raise SystemExit("Compose-assigned E2E network must be IPv4")
PY
export INCIDENTLENS_E2E_SUBNET="$cidr"
echo "Running real Playwright specs sequentially in project $run_id with isolated per-spec workspaces; artifacts: $artifacts_root"
timeout --signal=TERM --kill-after=10s "${INCIDENTLENS_E2E_STACK_TIMEOUT:-900s}" \
  "${compose[@]}" up --build --abort-on-container-exit --exit-code-from e2e e2e
