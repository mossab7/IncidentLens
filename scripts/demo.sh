#!/usr/bin/env bash
set -euo pipefail

# Compose gives inherited process variables priority over --env-file. Demo
# settings are generated and validated by this script, so ignore ambient
# application/demo overrides while preserving Docker's own environment.
unset DEMO_PROVIDER_CIDRS DEMO_DECISION_ENDPOINT_URL DEMO_DECISION_PROVIDER_MODE
unset DEMO_DECISION_MODEL DEMO_INTERNAL_TOKEN DEMO_RUN_ID DEMO_WORKSPACE_SLUG
unset DEMO_WORKSPACE_TOKEN DEMO_ALERTMANAGER_TOKEN
unset DEMO_FRONTEND_ORIGIN
unset SECURITY_MODE WORKSPACE_TOKENS WORKSPACE_ROLE_TOKENS
unset DEV_WORKSPACE_TOKENS DEV_WORKSPACE_ROLE_TOKENS WEBHOOK_WORKSPACE_TOKENS
unset INCIDENTLENS_DB_PORT INCIDENTLENS_API_PORT INCIDENTLENS_FRONTEND_PORT VITE_API_BASE_URL INCIDENTLENS_E2E_ARTIFACTS_DIR INCIDENTLENS_HOST_UID INCIDENTLENS_HOST_GID

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state_dir="${INCIDENTLENS_DEMO_STATE_DIR:-$repo_root/.incidentlens-demo}"
mkdir -p "$state_dir"
chmod 700 "$state_dir"
command_name="${1:-help}"
project=""
env_file=""
cleanup_on_exit=0
compose_file="$repo_root/compose.yaml"
demo_file="$repo_root/compose.demo.yaml"

die() { printf '%s\n' "$*" >&2; exit 2; }

allocate_ports() {
  python3 - <<'PY'
import socket
sockets = []
try:
    for _ in range(3):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sockets.append(sock)
    print(*(sock.getsockname()[1] for sock in sockets))
finally:
    for sock in sockets:
        sock.close()
PY
}

write_config() {
  project="$1"
  env_file="$2"
  frontend_api_url="$3"
  read -r db_port api_port frontend_port < <(allocate_ports)
  internal_token="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  run_id="$(python3 -c 'import uuid; print(uuid.uuid4().hex)')"
  cat > "$env_file" <<EOF
DEMO_PROVIDER_CIDRS=127.0.0.1/32
DEMO_INTERNAL_TOKEN=$internal_token
DEMO_RUN_ID=$run_id
DEMO_WORKSPACE_SLUG=demo
DEMO_WORKSPACE_TOKEN=dev-owner-token
DEMO_ALERTMANAGER_TOKEN=change-me-in-production
DEV_WORKSPACE_TOKENS=dev-owner-token:demo,dev-secondary-token:secondary
DEV_WORKSPACE_ROLE_TOKENS=dev-viewer-token:demo:viewer,dev-responder-token:demo:responder,dev-other-viewer-token:secondary:viewer
WEBHOOK_WORKSPACE_TOKENS=change-me-in-production:demo
INCIDENTLENS_DB_PORT=$db_port
INCIDENTLENS_API_PORT=$api_port
INCIDENTLENS_FRONTEND_PORT=$frontend_port
VITE_API_BASE_URL=$frontend_api_url
EOF
  chmod 600 "$env_file"
}

network_cidr() {
  local network_file="$state_dir/$project-network.json"
  timeout --signal=TERM --kill-after=5s 15s docker network inspect "${project}_default" > "$network_file"
  python3 - "$project" "$network_file" <<'PY'
import ipaddress, json, sys
project, path = sys.argv[1:]
items = json.load(open(path, encoding="utf-8"))
if len(items) != 1:
    raise SystemExit("expected exactly one default network for this Compose project")
network = items[0]
labels = network.get("Labels") or {}
if network.get("Name") != f"{project}_default":
    raise SystemExit("Compose default network name does not match this project")
if labels.get("com.docker.compose.project") != project or labels.get("com.docker.compose.network") != "default":
    raise SystemExit("refusing to trust a network not labeled for this Compose project")
configs = (network.get("IPAM") or {}).get("Config") or []
if len(configs) != 1 or not configs[0].get("Subnet"):
    raise SystemExit("expected one Compose-assigned IPv4 subnet")
subnet = ipaddress.ip_network(configs[0]["Subnet"], strict=True)
if subnet.version != 4 or not subnet.is_private or not 16 <= subnet.prefixlen <= 30:
    raise SystemExit("Compose-assigned provider network is outside the permitted private range")
print(subnet)
PY
}

compose_args() {
  COMPOSE=(docker compose -p "$project" --env-file "$env_file" -f "$compose_file" -f "$demo_file")
}

load_current() {
  [[ -f "$state_dir/current" ]] || die "No active demo project. Start one with scripts/demo.sh up."
  project="$(cat "$state_dir/current")"
  [[ "$project" =~ ^incidentlens-demo-[a-zA-Z0-9-]+$ ]] || die "Invalid stored demo project name"
  env_file="$state_dir/$project.env"
  [[ -f "$env_file" ]] || die "Active demo environment file is missing"
  compose_args
}

run_compose() {
  timeout --signal=TERM --kill-after=10s 300s "${COMPOSE[@]}" "$@"
}

record_cleanup_failure() {
  local status="$1"
  shift
  local marker="$state_dir/$project.cleanup-pending"
  local log="$state_dir/$project.cleanup.log"
  {
    printf 'project=%s\n' "$project"
    printf 'env_file=%s\n' "$env_file"
    printf 'compose_log=%s\n' "$log"
    printf 'cleanup_exit_code=%s\n' "$status"
    printf 'retry_command='
    printf '%q ' "${COMPOSE[@]}" "$@"
    printf '\n'
  } > "$marker"
  chmod 600 "$marker"
  printf 'Compose cleanup failed for %s (exit %s); metadata retained in %s and log %s. Retry the recorded command after checking the owned project.\n' \
    "$project" "$status" "$marker" "$log" >&2
}

cleanup_after_boot_failure() {
  local status=$?
  local cleanup_status=0
  local -a cleanup_args=(--profile demo down --remove-orphans --volumes)
  trap - EXIT
  if (( cleanup_on_exit )); then
    if timeout --signal=TERM --kill-after=5s 30s "${COMPOSE[@]}" "${cleanup_args[@]}" > "$state_dir/$project.cleanup.log" 2>&1; then
      rm -f "$env_file" "$state_dir/$project-network.json" "$state_dir/$project.cleanup-pending" "$state_dir/$project.cleanup.log"
      if [[ -f "$state_dir/current" && "$(cat "$state_dir/current")" == "$project" ]]; then
        rm -f "$state_dir/current"
      fi
    else
      cleanup_status=$?
      record_cleanup_failure "$cleanup_status" "${cleanup_args[@]}"
    fi
  fi
  if (( status == 0 && cleanup_status != 0 )); then
    status=$cleanup_status
  fi
  exit "$status"
}

cleanup_test_project() {
  local status=$?
  local cleanup_status=0
  local -a cleanup_args=(--profile demo --profile e2e down --remove-orphans --volumes)
  trap - EXIT
  if timeout --signal=TERM --kill-after=10s 60s "${COMPOSE[@]}" "${cleanup_args[@]}" > "$state_dir/$project.cleanup.log" 2>&1; then
    rm -f "$env_file" "$state_dir/$project-network.json" "$state_dir/$project.cleanup-pending" "$state_dir/$project.cleanup.log"
  else
    cleanup_status=$?
    record_cleanup_failure "$cleanup_status" "${cleanup_args[@]}"
  fi
  if (( status == 0 && cleanup_status != 0 )); then
    status=$cleanup_status
  fi
  exit "$status"
}

run_project_locked() {
  local lock_file="$state_dir/$project.lock"
  command -v flock >/dev/null || die "The demo requires flock (util-linux) to serialize seed and reset operations."
  export INCIDENTLENS_DEMO_LOCK_HELD=1
  timeout --signal=TERM --kill-after=5s 310s flock --exclusive --wait 300 "$lock_file" "$0" "$@"
}

run_manager_locked() {
  command -v flock >/dev/null || die "The demo requires flock (util-linux) to serialize lifecycle commands."
  export INCIDENTLENS_DEMO_MANAGER_LOCK_HELD=1
  timeout --signal=TERM --kill-after=5s 310s flock --exclusive --wait 300 "$state_dir/manager.lock" "$0" "$@"
}

boot_stack() {
  compose_args
  cleanup_on_exit=1
  trap cleanup_after_boot_failure EXIT
  run_compose --profile demo up -d db prometheus loki demo-workload
  cidr="$(network_cidr)"
  python3 - "$env_file" "$cidr" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
lines = [line for line in path.read_text().splitlines() if not line.startswith("DEMO_PROVIDER_CIDRS=")]
lines.append(f"DEMO_PROVIDER_CIDRS={sys.argv[2]}")
path.write_text("\n".join(lines) + "\n")
PY
  run_compose --profile demo up -d --build --wait --wait-timeout 180 api worker frontend
  cleanup_on_exit=0
  trap - EXIT
}

case "$command_name" in
  up)
    if [[ "${INCIDENTLENS_DEMO_MANAGER_LOCK_HELD:-0}" != 1 ]]; then
      run_manager_locked "$@"
      exit $?
    fi
    [[ ! -f "$state_dir/current" ]] || die "Demo project $(cat "$state_dir/current") is already registered; run scripts/demo.sh down first."
    project="incidentlens-demo-$$-$RANDOM"
    env_file="$state_dir/$project.env"
    write_config "$project" "$env_file" "http://localhost:8000"
    # Use the allocated API port consistently in both Vite and Compose.
    api_port="$(awk -F= '$1=="INCIDENTLENS_API_PORT" {print $2}' "$env_file")"
    frontend_port="$(awk -F= '$1=="INCIDENTLENS_FRONTEND_PORT" {print $2}' "$env_file")"
    python3 - "$env_file" "$api_port" "$frontend_port" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1]); api_port=sys.argv[2]; frontend_port=sys.argv[3]
lines=[line for line in path.read_text().splitlines() if not line.startswith(("VITE_API_BASE_URL=", "DEMO_FRONTEND_ORIGIN="))]
lines.append(f"VITE_API_BASE_URL=http://127.0.0.1:{api_port}")
lines.append(f"DEMO_FRONTEND_ORIGIN=http://127.0.0.1:{frontend_port}")
path.write_text("\n".join(lines)+"\n")
PY
    printf '%s\n' "$project" > "$state_dir/current.tmp"
    mv "$state_dir/current.tmp" "$state_dir/current"
    boot_stack
    printf 'Demo is running at http://127.0.0.1:%s (project %s).\n' "$(awk -F= '$1=="INCIDENTLENS_FRONTEND_PORT" {print $2}' "$env_file")" "$project"
    printf 'List scenarios with scripts/demo.sh list; seed with scripts/demo.sh scenario <id>.\n'
    ;;
  scenario)
    [[ $# -eq 2 && "$2" =~ ^[a-z0-9-]{1,64}$ ]] || die "Usage: scripts/demo.sh scenario <scenario-id>"
    load_current
    if [[ "${INCIDENTLENS_DEMO_MANAGER_LOCK_HELD:-0}" != 1 ]]; then
      run_manager_locked "$@"
      exit $?
    fi
    if [[ "${INCIDENTLENS_DEMO_LOCK_HELD:-0}" != 1 ]]; then
      run_project_locked "$@"
      exit $?
    fi
    run_compose --profile demo run --rm -e DEMO_COMMAND=seed -e "DEMO_SCENARIO_ID=$2" demo-seeder
    ;;
  reset)
    load_current
    if [[ "${INCIDENTLENS_DEMO_MANAGER_LOCK_HELD:-0}" != 1 ]]; then
      run_manager_locked "$@"
      exit $?
    fi
    if [[ "${INCIDENTLENS_DEMO_LOCK_HELD:-0}" != 1 ]]; then
      run_project_locked "$@"
      exit $?
    fi
    run_compose --profile demo run --rm -e DEMO_COMMAND=reset demo-seeder
    # Loki has no host-published volume in the demo stack. Recreating only this
    # project's Loki container clears local telemetry history for a clean rerun.
    run_compose --profile demo rm --force --stop loki
    run_compose --profile demo up -d --wait --wait-timeout 90 loki
    ;;
  list)
    load_current
    run_compose --profile demo run --rm -e DEMO_COMMAND=list demo-seeder
    ;;
  test)
    project="incidentlens-demo-test-$$-$RANDOM"
    env_file="$state_dir/$project.env"
    artifacts_dir="$state_dir/$project-artifacts"
    write_config "$project" "$env_file" "http://api:8000"
    mkdir -p "$artifacts_dir"
    chmod 700 "$artifacts_dir"
    host_uid="$(id -u)"
    host_gid="$(id -g)"
    [[ "$host_uid" =~ ^[0-9]+$ && "$host_gid" =~ ^[0-9]+$ ]] || die "Unable to determine numeric host UID/GID for E2E artifacts"
    printf 'INCIDENTLENS_E2E_ARTIFACTS_DIR=%s\n' "$artifacts_dir" >> "$env_file"
    printf 'INCIDENTLENS_HOST_UID=%s\nINCIDENTLENS_HOST_GID=%s\n' "$host_uid" "$host_gid" >> "$env_file"
    compose_file="$repo_root/compose.yaml"
    demo_file="$repo_root/compose.demo.yaml"
    compose_args
    COMPOSE+=( -f "$repo_root/compose.demo.e2e.yaml" )
    cleanup_on_exit=1
    trap cleanup_test_project EXIT
    run_compose --profile demo --profile e2e up -d db prometheus loki demo-workload
    cidr="$(network_cidr)"
    python3 - "$env_file" "$cidr" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1]); lines=[line for line in path.read_text().splitlines() if not line.startswith("DEMO_PROVIDER_CIDRS=")]
lines.append(f"DEMO_PROVIDER_CIDRS={sys.argv[2]}")
path.write_text("\n".join(lines)+"\n")
PY
    run_compose --profile demo --profile e2e up -d --build --wait --wait-timeout 180 api worker frontend
    timeout --signal=TERM --kill-after=10s 900s "${COMPOSE[@]}" --profile demo --profile e2e run --rm e2e
    run_compose --profile demo stop prometheus loki
    running_telemetry="$(run_compose --profile demo ps --status running --services prometheus loki)"
    [[ -z "$running_telemetry" ]] || die "Telemetry outage setup failed; providers are still running: $running_telemetry"
    timeout --signal=TERM --kill-after=10s 180s "${COMPOSE[@]}" --profile demo --profile e2e run --rm --no-deps -e E2E_SPEC_FILE=/app/frontend/e2e/demo-outage.spec.ts e2e
    run_compose --profile demo up -d --wait --wait-timeout 90 prometheus loki decision-outage
    python3 - "$env_file" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
keys = (
    "DEMO_DECISION_PROVIDER_MODE=",
    "DEMO_DECISION_ENDPOINT_URL=",
    "DEMO_DECISION_MODEL=",
)
lines = [line for line in path.read_text().splitlines() if not line.startswith(keys)]
lines.extend((
    "DEMO_DECISION_PROVIDER_MODE=openai_compatible",
    "DEMO_DECISION_ENDPOINT_URL=http://decision-outage:8080/v1",
    "DEMO_DECISION_MODEL=incidentlens-demo-unavailable",
))
path.write_text("\n".join(lines) + "\n")
PY
    run_compose --profile demo --profile e2e up -d --wait --wait-timeout 180 --force-recreate api worker
    timeout --signal=TERM --kill-after=10s 180s "${COMPOSE[@]}" --profile demo --profile e2e run --rm --no-deps -e E2E_SPEC_FILE=/app/frontend/e2e/demo-model-outage.spec.ts e2e
    ;;
  down)
    if [[ "${INCIDENTLENS_DEMO_MANAGER_LOCK_HELD:-0}" != 1 ]]; then
      run_manager_locked "$@"
      exit $?
    fi
    load_current
    timeout --signal=TERM --kill-after=10s 60s "${COMPOSE[@]}" --profile demo down --remove-orphans --volumes
    rm -f "$state_dir/current" "$state_dir/$project.env" "$state_dir/$project-network.json" "$state_dir/$project.cleanup-pending" "$state_dir/$project.cleanup.log"
    printf 'Removed only demo project %s and its project-scoped volumes.\n' "$project"
    ;;
  help|--help|-h)
    cat <<'EOF'
Usage: scripts/demo.sh <up|list|scenario <id>|reset|test|down>

`up` starts an isolated local demo project. `scenario` ingests one catalog scenario
through the instrumented workload and real Alertmanager HTTP endpoint. Open the
printed frontend URL and start an investigation from its incident row. `reset`
clears only the authenticated demo workspace and resets workload counters. `test`
starts a disposable isolated project and runs the real seven-scenario Playwright flow.
`down` removes only the active demo project's containers and volumes.
EOF
    ;;
  *) die "Unknown command: $command_name" ;;
esac
