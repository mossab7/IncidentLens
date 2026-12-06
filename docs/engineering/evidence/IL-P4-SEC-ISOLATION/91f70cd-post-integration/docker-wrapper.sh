#!/usr/bin/env bash
set -euo pipefail
real=${POSTINTEGRATION_REAL_DOCKER:-/usr/bin/docker}
if [[ ${1-} == compose ]]; then
  shift
  is_e2e=0
  args=("$@")
  for ((i=0; i<${#args[@]}; i++)); do
    if [[ ${args[$i]} == --profile && ${args[$((i+1))]-} == e2e ]]; then is_e2e=1; break; fi
  done
  if [[ $is_e2e == 1 ]]; then
    exec "$real" compose -f "$POSTINTEGRATION_REPO/compose.yaml" -f /tmp/incidentlens-p4-postintegration-docker/e2e-network.yaml "$@"
  fi
  exec "$real" compose -f "$POSTINTEGRATION_REPO/compose.yaml" -f /tmp/incidentlens-p4-postintegration-docker/db-network.yaml "$@"
fi
exec "$real" "$@"
