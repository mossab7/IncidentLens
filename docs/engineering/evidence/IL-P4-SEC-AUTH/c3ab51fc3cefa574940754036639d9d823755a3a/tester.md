# Independent tester report

- Result: **PASS**
- Candidate: `c3ab51fc3cefa574940754036639d9d823755a3a`
- Required base: `f69b5ec4daf036afef744faecdee807f6d9620d6`
- Tester worktree: `/tmp/incidentlens-p4-auth-tester-c3ab51f` (fresh, detached)
- Started: 2026-12-01 00:49:55 UTC
- Completed: 2026-12-01 00:54:30 UTC

## Provenance and cleanliness

The candidate SHA matched exactly. The required base is an ancestor (exit 0); rejected commits `366e0c3154af520f2ea70693e4bb1b0232d026aa` and `8514506ad943939e09a43e37c590ce7148ebbc0a` are not ancestors (both `git merge-base --is-ancestor` commands exited 1). The fresh worktree was clean before evidence files were written. After testing, tracked files remained clean; only this evidence directory is untracked.

## Results

| Check | Command / setup | Exit | Result |
|---|---|---:|---|
| Focused unit | `PYTHONPATH=backend timeout 120 uv run pytest tests/test_auth_security.py -q` | 0 | 18 passed |
| PostgreSQL HTTP integration | `TEST_DATABASE_URL=postgresql+asyncpg://incidentlens:incidentlens@localhost:5547/incidentlens PYTHONPATH=backend timeout 180 uv run pytest tests/integration/test_auth_security.py tests/integration/test_api_lifecycle.py -q` | 0 | 10 passed |
| Ruff | `uv run ruff check backend tests` | 0 | Passed |
| Ruff format | `uv run ruff format --check backend tests` | 0 | 62 files formatted |
| Mypy | `uv run mypy backend` | 0 | 40 source files clean |
| Full gate | `timeout 1200 ./scripts/verify.sh` with isolated env below | 0 | 111 unit, 35 PostgreSQL integration, frontend checks/build, Compose builds and config, 2 Playwright E2E journeys, agent setup docs all passed |

The focused security tests cover generated `secrets.token_hex(32)` production credentials, exact-format and weak/patterned credential rejection (example strings, repeated and near-periodic blocks, long runs and monotonic patterns), duplicate token entries, user/webhook credential overlap, safe settings/error representations, production startup fail-closed behavior, and development-mode compatibility. Real HTTP tests cover missing/malformed/unknown user credentials, workspace-selected user auth, cross-workspace isolation, and webhook token workspace mapping despite forged payload workspace fields.

## Isolated Compose setup

The machine's occupied Docker pool included 172.17.0.0/16 through 172.31.0.0/16 and 192.168.0.0/16 in /20 blocks. `ip route` showed no 10.241.0.0/16 route. I used explicit, separate subnets for the focused database and full-gate Compose projects and non-default host ports.

- Focused HTTP DB: project `incidentlens-p4-auth-test`, subnet `10.241.17.0/24`, host DB port 5547. Created with `/tmp/incidentlens-p4-auth-compose.override.yaml`; migration command was `COMPOSE_PROJECT_NAME=incidentlens-p4-auth-test docker compose -f compose.yaml -f /tmp/incidentlens-p4-auth-compose.override.yaml run --rm --no-deps api ../.venv/bin/alembic upgrade head` (exit 0).
- Full gate: temporary Docker wrapper at `/tmp/incidentlens-p4-auth-bin/docker` selected subnet `10.241.20.0/24` for `incidentlens-p4-auth-verify` and `10.241.21.0/24` for `incidentlens-e2e`, then ran `/usr/bin/docker`. Its override `/tmp/incidentlens-p4-auth-compose.verify.yaml` set database/API/frontend host ports to 5548/18048/15148 and mapped the E2E project to 5549/18049/15149. Both Compose configurations passed `docker compose config --quiet`.
- Full-gate invocation: `PATH=/tmp/incidentlens-p4-auth-bin:$PATH COMPOSE_PROJECT_NAME=incidentlens-p4-auth-verify INCIDENTLENS_DB_PORT=5548 INCIDENTLENS_API_PORT=18048 INCIDENTLENS_FRONTEND_PORT=15148 INCIDENTLENS_E2E_DB_PORT=5549 INCIDENTLENS_E2E_API_PORT=18049 INCIDENTLENS_E2E_FRONTEND_PORT=15149 timeout 1200 ./scripts/verify.sh` (exit 0).

Both owned projects were brought down without `--volumes`; their volumes and built images were preserved. The E2E project cleaned up its own Compose resources using the repository script's normal cleanup.

## Logs

- `tester.log`: focused unit, migration, PostgreSQL integration and scoped cleanup commands with timestamps and exit codes.
- `ruff-check.log`, `ruff-format.log`, `mypy.log`: static checks.
- `full-verify.log`: exact isolated full-gate invocation, output, timestamps and exit code.
