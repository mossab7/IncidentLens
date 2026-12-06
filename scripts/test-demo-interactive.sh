#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state_dir="$repo_root/.incidentlens-demo-host-origin-${BASHPID}-${RANDOM}"
artifacts_dir="$state_dir/artifacts"
mkdir -p "$artifacts_dir"
chmod 700 "$state_dir" "$artifacts_dir"
project=""
env_file=""

cleanup() {
  local status=$?
  local cleanup_status=0
  trap - EXIT
  if [[ -f "$state_dir/current" ]]; then
    if timeout --signal=TERM --kill-after=10s 75s env INCIDENTLENS_DEMO_STATE_DIR="$state_dir" \
      "$repo_root/scripts/demo.sh" down > "$state_dir/down.log" 2>&1; then
      :
    else
      cleanup_status=$?
      cat "$state_dir/down.log" >&2 || true
      printf 'Interactive demo cleanup failed; owned state preserved at %s\n' "$state_dir" >&2
    fi
  fi
  if (( status == 0 && cleanup_status != 0 )); then status=$cleanup_status; fi
  if (( status == 0 )); then
    rm -rf -- "$state_dir"
  else
    printf 'Interactive demo failure artifacts preserved at %s\n' "$state_dir" >&2
  fi
  exit "$status"
}
trap cleanup EXIT

timeout --signal=TERM --kill-after=15s 480s env INCIDENTLENS_DEMO_STATE_DIR="$state_dir" \
  "$repo_root/scripts/demo.sh" up > "$state_dir/up.log" 2>&1
cat "$state_dir/up.log"
project="$(cat "$state_dir/current")"
[[ "$project" =~ ^incidentlens-demo-[a-zA-Z0-9-]+$ ]] || {
  printf 'Invalid project recorded by demo startup\n' >&2
  exit 1
}
env_file="$state_dir/$project.env"
[[ -f "$env_file" ]] || { printf 'Demo environment file missing\n' >&2; exit 1; }
frontend_port="$(awk -F= '$1=="INCIDENTLENS_FRONTEND_PORT" {print $2}' "$env_file")"
api_port="$(awk -F= '$1=="INCIDENTLENS_API_PORT" {print $2}' "$env_file")"
configured_origin="$(awk -F= '$1=="DEMO_FRONTEND_ORIGIN" {print $2}' "$env_file")"
frontend_url="http://127.0.0.1:$frontend_port"
api_url="http://127.0.0.1:$api_port"
[[ "$configured_origin" == "$frontend_url" ]] || {
  printf 'Configured CORS origin does not match printed frontend URL\n' >&2
  exit 1
}
grep -Fq "Demo is running at $frontend_url (project $project)." "$state_dir/up.log" || {
  printf 'Startup output does not advertise the frontend URL configured for CORS\n' >&2
  exit 1
}

timeout --signal=TERM --kill-after=10s 180s env INCIDENTLENS_DEMO_STATE_DIR="$state_dir" \
  "$repo_root/scripts/demo.sh" scenario checkout-5xx

# compose.yaml defines the pinned Playwright e2e image. Keep the interactive
# demo overlay but omit compose.demo.e2e.yaml, which changes the frontend API
# URL back to the internal-only Compose origin and masks the browser CORS path.
# Compose run has no --network option, so a task-only overlay places just the
# browser container on host networking to reach the published loopback ports.
compose=(docker compose -p "$project" -f "$repo_root/compose.yaml" -f "$repo_root/compose.demo.yaml" --env-file "$env_file")
host_e2e_compose=("${compose[@]}" -f "$repo_root/compose.demo.host-e2e.yaml")
host_uid="$(id -u)"
host_gid="$(id -g)"
timeout --signal=TERM --kill-after=15s 600s "${compose[@]}" --profile demo --profile e2e build e2e
timeout --signal=TERM --kill-after=10s 240s "${host_e2e_compose[@]}" --profile demo --profile e2e run --rm --no-deps \
  --user "$host_uid:$host_gid" -v "$artifacts_dir:/artifacts" \
  -e HOME=/tmp -e PLAYWRIGHT_OUTPUT_DIR=/artifacts/playwright \
  -e PLAYWRIGHT_JSON_OUTPUT_FILE=/artifacts/results.json \
  -e DEMO_HOST_FRONTEND_URL="$frontend_url" -e DEMO_HOST_API_URL="$api_url" \
  -e DEMO_WORKSPACE_TOKEN=dev-owner-token e2e sh -c '
    set -eu
    attempts=0
    until curl -fsS "$DEMO_HOST_FRONTEND_URL" >/dev/null && curl -fsS "$DEMO_HOST_API_URL/readyz" >/dev/null; do
      attempts=$((attempts + 1))
      if [ "$attempts" -ge 60 ]; then echo "host-published demo services did not become ready" >&2; exit 1; fi
      sleep 1
    done
    exec pnpm exec playwright test e2e/demo-host-origin.spec.ts --workers=1
  '

printf 'Host-origin browser regression passed for project %s\n' "$project"
