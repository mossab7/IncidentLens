# IL-P4-SEC-AUTH tester report

- Role: independent tester
- Status: **FAIL / full verification NOT_RUN**
- Candidate: `8514506ad943939e09a43e37c590ce7148ebbc0a`
- Base: `f69b5ec4daf036afef744faecdee807f6d9620d6`
- Candidate worktree: `/tmp/incidentlens-p4-auth-test-8514506` (detached HEAD; source tree clean before evidence files)
- Start: `2026-12-01T00:42:26Z`
- End: `2026-12-01T00:43:46Z`

## Results

- `PYTHONPATH=backend timeout 120 uv run pytest tests/test_auth_security.py -q` — **PASS**, exit 0; 13 passed.
- PostgreSQL integration — **PASS**, exit 0; 10 passed. Command: `TEST_DATABASE_URL=postgresql+asyncpg://incidentlens:incidentlens@localhost:15434/incidentlens PYTHONPATH=backend timeout 180 uv run pytest tests/integration/test_auth_security.py tests/integration/test_api_lifecycle.py -q`. Prepared isolated DB with `docker compose run --rm --no-deps api ../.venv/bin/alembic upgrade head` (exit 0).
- `uv run ruff check backend tests` — **PASS**, exit 0.
- `uv run ruff format --check backend tests` — **PASS**, exit 0.
- `PYTHONPATH=backend uv run mypy backend/app` — **PASS**, exit 0.
- `timeout 1200 ./scripts/verify.sh` — **NOT_RUN**, per supervisor instruction after reviewer found a security gap in this exact SHA: `0123456789abcdef` repeated four times satisfies the candidate's 64-hex-character and 12-distinct-character checks.

## Isolation and cleanup

Used Compose project `ilp4auth8514`, subnet `10.254.0.0/24`, PostgreSQL host port `15434`; inspected existing Docker networks and selected an unused subnet. Task-owned Compose resources were removed with `docker compose down` (exit 0). No source files were edited. Candidate SHA and tree were checked before testing; merge base with requested base is exactly `f69b5ec4daf036afef744faecdee807f6d9620d6`.

## Evidence files

- `auth-unit.log`
- `postgres-integration.log`
- `ruff-check.log`
- `ruff-format.log`
- `mypy.log`
- `run.log`
