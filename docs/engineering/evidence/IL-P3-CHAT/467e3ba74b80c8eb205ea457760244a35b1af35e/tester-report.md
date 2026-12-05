# IL-P3-CHAT independent test report

- Candidate SHA: `467e3ba74b80c8eb205ea457760244a35b1af35e`
- Worktree: `/tmp/incidentlens-p3-chat-clean-integration`
- Tester: independent exact-SHA acceptance test
- Result: **PASS** for tested criteria
- Source tree: candidate unchanged; only this evidence directory is untracked.

## Commands and results

| Check | Command | Result | Evidence |
|---|---|---:|---|
| Focused backend unit | `env PYTHONPATH=backend uv run pytest tests/test_chat.py -q` | PASS, 9 passed | `backend-unit.log` |
| PostgreSQL schema migration | `docker compose -p incidentlens-p3-chat-int -f compose.yaml -f /tmp/chat-compose-override.yaml run --rm --no-deps api ../.venv/bin/alembic upgrade head` | PASS | `db-migrate.log` |
| Real PostgreSQL chat HTTP integration | `env TEST_DATABASE_URL=postgresql+asyncpg://incidentlens:incidentlens@localhost:15463/incidentlens PYTHONPATH=backend uv run pytest tests/integration/test_chat_http.py -q` | PASS, 7 passed | `chat-http-integration.log` |
| Ruff format | `uv run ruff format --check backend tests` | PASS | `ruff-format.log` |
| Ruff lint | `uv run ruff check backend tests` | PASS | `ruff-check.log` |
| Mypy | `env PYTHONPATH=backend uv run mypy backend/app` | PASS, 32 source files | `mypy.log` |
| Frontend lint | `docker compose -p incidentlens-p3-chat-int -f compose.yaml -f /tmp/chat-compose-override.yaml run --rm --no-deps frontend pnpm lint` | PASS | `frontend-lint.log` |
| Frontend typecheck | `docker compose -p incidentlens-p3-chat-int -f compose.yaml -f /tmp/chat-compose-override.yaml run --rm --no-deps frontend pnpm test` | PASS | `frontend-test.log` |
| Frontend production build | `docker compose -p incidentlens-p3-chat-int -f compose.yaml -f /tmp/chat-compose-override.yaml run --rm --no-deps frontend pnpm build` | PASS | `frontend-build.log` |
| Compose browser E2E | `docker compose -p incidentlens-p3-chat-e2e -f compose.yaml -f /tmp/chat-compose-e2e-override.yaml --profile e2e up --build --abort-on-container-exit --exit-code-from e2e e2e` | PASS, 2/2 Playwright tests | `compose-e2e-isolated-network.log` |
| Diff whitespace check | `git diff --check` | PASS | `git-diff-check.log` |

All test logs include UTC command start and exit timestamps. The real HTTP tests exercise citation withholding for invalid citations across HTTP/replay, authorized workspace/idempotency/limits, TCP disconnect/replay, worker restart after lease expiry without duplicate terminal events, concurrent workers claiming once, and provider timeout/cancellation persistence. The Compose browser tests exercise the actual frontend/API/worker/PostgreSQL stack and chat streaming/reconnect/citations/workspace isolation.

## Environment notes

The host lacks `rg`, Node, and Corepack, and the Docker daemon's default bridge address pools are exhausted by retained unrelated project networks. I used isolated Compose project names and ports, an isolated explicit E2E bridge network (`10.254.0.0/24`), and task-owned DB volumes. A first E2E attempt accidentally shared the integration project network and both tests failed because duplicate Compose `db` aliases made the API reach the wrong database. That run is retained as `compose-e2e.log`; after stopping only this task's integration DB and rerunning on the explicit isolated network, Playwright passed 2/2. Task-owned containers were removed after completion; volumes were retained. No unrelated containers, networks, or volumes were removed.

The first shell attempt also lacked the backend `PYTHONPATH` and host Corepack; those failed setup attempts are preserved in `backend-chat-integration.log` and the initial frontend logs, and the corrected commands above passed.
