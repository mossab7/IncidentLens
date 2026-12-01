#!/usr/bin/env bash
set -euo pipefail

project="${INCIDENTLENS_E2E_PROJECT:-incidentlens-e2e${CI:+-ci}}"
export COMPOSE_PROJECT_NAME="$project"
export INCIDENTLENS_DB_PORT="${INCIDENTLENS_E2E_DB_PORT:-15433}"
export INCIDENTLENS_API_PORT="${INCIDENTLENS_E2E_API_PORT:-18000}"
export INCIDENTLENS_FRONTEND_PORT="${INCIDENTLENS_E2E_FRONTEND_PORT:-15173}"
export VITE_API_BASE_URL="http://api:8000"

cleanup() {
  status=$?
  if [ "$status" -ne 0 ]; then
    docker compose --profile e2e logs --no-color || true
  fi
  docker compose --profile e2e down --remove-orphans --volumes || true
  exit "$status"
}
trap cleanup EXIT

docker compose --profile e2e up --build --abort-on-container-exit --exit-code-from e2e e2e
