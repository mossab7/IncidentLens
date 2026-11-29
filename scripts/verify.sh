#!/usr/bin/env bash
set -euo pipefail
uv run ruff format --check backend tests
uv run ruff check backend tests
PYTHONPATH=backend uv run mypy backend/app
PYTHONPATH=backend uv run pytest tests -q --ignore=tests/integration
make test-integration
docker compose config --quiet
docker compose build api worker frontend
./scripts/verify-agent-setup.sh
