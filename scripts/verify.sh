#!/usr/bin/env bash
set -euo pipefail

pnpm_frontend() {
  if command -v corepack >/dev/null 2>&1; then
    corepack pnpm --dir frontend "$@"
  elif command -v pnpm >/dev/null 2>&1; then
    pnpm --dir frontend "$@"
  else
    # The pinned Node image contains Corepack/pnpm, so the complete gate remains
    # reproducible on Python-only developer hosts and in CI alike.
    docker compose build frontend
    docker compose run --rm --no-deps frontend pnpm "$@"
  fi
}

uv run ruff format --check backend tests
uv run ruff check backend tests
PYTHONPATH=backend uv run mypy backend/app
PYTHONPATH=backend uv run pytest tests -q --ignore=tests/integration
make test-integration
pnpm_frontend install --frozen-lockfile
pnpm_frontend lint
pnpm_frontend test
pnpm_frontend build
docker compose config --quiet
docker compose build api worker frontend
./scripts/run-e2e.sh
./scripts/test-grafana-e2e.sh
./scripts/demo.sh test
./scripts/test-demo-interactive.sh
./scripts/verify-agent-setup.sh
