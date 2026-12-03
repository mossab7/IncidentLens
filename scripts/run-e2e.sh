#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose=(docker compose -f "$repo_root/compose.yaml" -f "$repo_root/compose.e2e.yaml" --profile e2e)
run_id="${INCIDENTLENS_E2E_PROJECT:-incidentlens-e2e${CI:+-ci}}-${BASHPID}-${RANDOM}"
artifacts_root="${INCIDENTLENS_E2E_ARTIFACTS_DIR:-${TMPDIR:-/tmp}/incidentlens-e2e-artifacts-$run_id}"
db_base="${INCIDENTLENS_E2E_DB_PORT:-15433}"
api_base="${INCIDENTLENS_E2E_API_PORT:-18000}"
frontend_base="${INCIDENTLENS_E2E_FRONTEND_PORT:-15173}"
network_base="${INCIDENTLENS_E2E_NETWORK:-incidentlens-e2e}-${BASHPID}-${RANDOM}"
subnet_base="${INCIDENTLENS_E2E_SUBNET-}"
export VITE_API_BASE_URL="http://api:8000"

if [[ -n "$subnet_base" ]]; then
  # Accept only a canonical IPv4 /24 network. Incrementing the third octet
  # must remain a valid subnet for every selected spec.
  if [[ ! "$subnet_base" =~ ^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})\.0/24$ ]]; then
    echo "Invalid INCIDENTLENS_E2E_SUBNET '$subnet_base'; expected IPv4 network A.B.C.0/24" >&2
    exit 2
  fi
  subnet_a="${BASH_REMATCH[1]}"
  subnet_b="${BASH_REMATCH[2]}"
  subnet_c="${BASH_REMATCH[3]}"
  for octet in "$subnet_a" "$subnet_b" "$subnet_c"; do
    if ((10#$octet > 255)); then
      echo "Invalid INCIDENTLENS_E2E_SUBNET '$subnet_base'; octets must be between 0 and 255" >&2
      exit 2
    fi
  done
  subnet_a=$((10#$subnet_a))
  subnet_b=$((10#$subnet_b))
  subnet_c=$((10#$subnet_c))
fi

# Each spec gets a new project, database volume, and owned bridge network.
specs=("$repo_root"/frontend/e2e/*.spec.ts)
if [[ "${RUN_GRAFANA_E2E:-0}" != "1" ]]; then
  filtered=()
  for spec in "${specs[@]}"; do
    [[ "$spec" == */grafana.spec.ts ]] || filtered+=("$spec")
  done
  specs=("${filtered[@]}")
fi
if ((${#specs[@]} == 0)); then
  echo "No Playwright specs selected" >&2
  exit 2
fi
if [[ -n "$subnet_base" ]] && ((subnet_c + ${#specs[@]} - 1 > 255)); then
  echo "INCIDENTLENS_E2E_SUBNET '$subnet_base' has too few consecutive /24 subnets for ${#specs[@]} specs" >&2
  exit 2
fi
artifacts_root="$(mkdir -p "$artifacts_root" && cd "$artifacts_root" && pwd)"

for index in "${!specs[@]}"; do
  spec="${specs[$index]}"
  name="$(basename "$spec" .spec.ts)"
  project="$run_id-$name"
  network="$network_base-$name"
  artifact_dir="$artifacts_root/$name"
  mkdir -p "$artifact_dir"
  export COMPOSE_PROJECT_NAME="$project"
  export INCIDENTLENS_E2E_NETWORK="$network"
  network_args=(--driver bridge)
  if [[ -n "$subnet_base" ]]; then
    subnet="$subnet_a.$subnet_b.$((subnet_c + index)).0/24"
    export INCIDENTLENS_E2E_SUBNET="$subnet"
    network_args+=(--subnet "$subnet")
  else
    unset INCIDENTLENS_E2E_SUBNET
  fi
  export INCIDENTLENS_DB_PORT=$((db_base + index))
  export INCIDENTLENS_API_PORT=$((api_base + index))
  export INCIDENTLENS_FRONTEND_PORT=$((frontend_base + index))
  export INCIDENTLENS_E2E_ARTIFACTS_DIR="$artifact_dir"
  export E2E_SPEC_FILE="/app/frontend/e2e/$name.spec.ts"
  export PLAYWRIGHT_OUTPUT_DIR="/artifacts/playwright"
  export PLAYWRIGHT_JSON_OUTPUT_FILE="/artifacts/results.json"
  owned_network=0

  cleanup_spec() {
    local status="${1:-$?}"
    local cleanup_status=0
    if ((status != 0)); then
      timeout --signal=TERM --kill-after=5s 20s "${compose[@]}" logs --no-color > "$artifact_dir/compose.log" 2>&1 || true
    fi
    if timeout --signal=TERM --kill-after=5s 30s "${compose[@]}" down --remove-orphans --volumes > "$artifact_dir/cleanup-compose.log" 2>&1; then
      :
    else
      cleanup_status=$?
      echo "Compose cleanup failed for project $project (exit $cleanup_status); see $artifact_dir/cleanup-compose.log" >&2
    fi
    if ((owned_network)); then
      if timeout --signal=TERM --kill-after=5s 10s docker network rm "$network" > "$artifact_dir/cleanup-network.log" 2>&1; then
        :
      else
        local network_status=$?
        echo "Owned network cleanup failed for $network (exit $network_status); see $artifact_dir/cleanup-network.log" >&2
        if ((cleanup_status == 0)); then
          cleanup_status=$network_status
        fi
      fi
    fi
    if ((status != 0)); then
      return "$status"
    fi
    return "$cleanup_status"
  }
  cleanup_on_exit() {
    local status=$?
    trap - EXIT
    set +e
    cleanup_spec "$status"
    local cleanup_status=$?
    if ((status == 0 && cleanup_status != 0)); then
      exit "$cleanup_status"
    fi
    exit "$status"
  }
  trap cleanup_on_exit EXIT

  timeout --signal=TERM --kill-after=5s 10s docker network create "${network_args[@]}" "$network" >/dev/null
  owned_network=1
  echo "Running $name in project $project (artifacts: $artifact_dir)"
  set +e
  timeout --signal=TERM --kill-after=10s "${INCIDENTLENS_E2E_SPEC_TIMEOUT:-300s}" \
    "${compose[@]}" up --build --abort-on-container-exit --exit-code-from e2e e2e
  status=$?
  cleanup_spec "$status"
  cleanup_status=$?
  trap - EXIT
  set -e
  if ((status != 0)); then
    exit "$status"
  fi
  if ((cleanup_status != 0)); then
    exit "$cleanup_status"
  fi
done
