#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fixture_dir="$repo_root/tests/fixtures/grafana"
compose_file="$fixture_dir/docker-compose.yaml"
scratch="$(mktemp -d "$repo_root/.grafana-e2e.XXXXXX")"
project="incidentlens-grafana-${BASHPID}-${RANDOM}"
port_file="$scratch/port"
env_file="$scratch/compose.env"
logs_file="$scratch/compose.log"

python3 - "$port_file" <<'PY'
import socket, sys
sock = socket.socket()
sock.bind(("127.0.0.1", 0))
with open(sys.argv[1], "w", encoding="ascii") as output:
    output.write(str(sock.getsockname()[1]) + "\n")
sock.close()
PY
read -r grafana_port < "$port_file"
export GRAFANA_HOST_PORT="$grafana_port"
if [[ -z "${GRAFANA_TEST_CIDR:-}" ]]; then
  python3 - "$repo_root" "$scratch/network" <<'PY'
import ipaddress, json, pathlib, subprocess, sys
ids = subprocess.check_output(["docker", "network", "ls", "-q"], text=True).split()
used = []
if ids:
    items = json.loads(subprocess.check_output(["docker", "network", "inspect", *ids], text=True))
    for item in items:
        for config in item.get("IPAM", {}).get("Config") or []:
            if config.get("Subnet"):
                used.append(ipaddress.ip_network(config["Subnet"], strict=False))
pool = ipaddress.ip_network("10.240.0.0/16")
selected = next((candidate for candidate in pool.subnets(new_prefix=24)
                 if all(not candidate.overlaps(network) for network in used)), None)
if selected is None:
    raise SystemExit("No free /24 network found in 10.240.0.0/16; set GRAFANA_TEST_CIDR")
pathlib.Path(sys.argv[2]).write_text(str(selected) + "\n", encoding="ascii")
PY
  read -r GRAFANA_TEST_CIDR < "$scratch/network"
fi
export GRAFANA_TEST_CIDR
printf 'Grafana E2E network: %s; host port: %s\n' "$GRAFANA_TEST_CIDR" "$GRAFANA_HOST_PORT"
printf 'GRAFANA_TEST_TOKEN=bootstrap-placeholder\nGRAFANA_TEST_CIDR=%s\n' "$GRAFANA_TEST_CIDR" > "$env_file"
chmod 600 "$env_file"

cleanup() {
  status=$?
  if (( status != 0 )); then
    docker compose -p "$project" -f "$compose_file" --env-file "$env_file" logs --no-color api e2e > "$logs_file" 2>&1 || true
    tail -n 80 "$logs_file" >&2
  fi
  docker compose -p "$project" -f "$compose_file" --env-file "$env_file" down --volumes --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$scratch"
  exit "$status"
}
trap cleanup EXIT

docker compose -p "$project" -f "$compose_file" --env-file "$env_file" up -d db grafana
published_grafana="$(docker compose -p "$project" -f "$compose_file" --env-file "$env_file" port grafana 3000)"
if [[ "$published_grafana" != 127.0.0.1:* ]]; then
  printf 'Grafana test port must be loopback-only; got %s\n' "$published_grafana" >&2
  exit 1
fi
python3 "$fixture_dir/bootstrap_token.py" "$env_file"
docker compose -p "$project" -f "$compose_file" --env-file "$env_file" up -d --build api frontend
docker compose -p "$project" -f "$compose_file" --env-file "$env_file" run --rm --build e2e
