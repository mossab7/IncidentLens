# Independent tester report — IL-P4-SEC-ISOLATION

- Result: **PASS** for the exact frozen candidate below.
- Candidate SHA: `5c6d92fea837057dfdbd23fae9cb28bf4c1bf480`.
- Parent/base: `1fe4348fa8f438b6a1a5e964fcd27490293f0e39`.
- Fresh detached worktree: `/tmp/incidentlens-p4-isolation-test-5c6d92f`; source remained unchanged.

## Verification

- `uv sync --all-groups`: exit 0, 2026-12-01T15:55:13Z; log `environment-setup.log`.
- Scoped PostgreSQL startup and `alembic upgrade head`: exit 0, 2026-12-01T15:56:27Z–15:56:36Z; isolated project `ilp4-sec-isolation-r1-tester`, subnet `10.242.20.0/24`, loopback port 5551; log `postgres-startup.log`.
- Focused real-PostgreSQL HTTP/SSE/chat/auth suite: `TEST_DATABASE_URL=<disposable PostgreSQL at 127.0.0.1:5551> PYTHONPATH=backend timeout 240 uv run pytest tests/integration/test_workspace_isolation.py tests/integration/test_sse_http.py tests/integration/test_chat_http.py tests/integration/test_auth_security.py -q` — exit 0, **17 passed**, 2026-12-01T15:56:45Z–15:57:07Z; log `focused-tests.log`.
- `uv run ruff format --check backend tests && uv run ruff check backend tests && uv run mypy backend` — exit 0, **64 files formatted, Ruff passed, mypy 41 files clean**, 2026-12-01T15:57:21Z–15:57:42Z; log `static-checks.log`.
- Full `timeout 1200 ./scripts/verify.sh` with scoped Docker wrapper — exit 0, 2026-12-01T15:57:50Z–16:00:18Z. Results: **111 unit tests**, **40 PostgreSQL integration tests**, frontend lint/type/build, Compose config/builds, agent setup check, and **2 real Playwright E2E tests passed**. Full output is `full-verify.log`.

## Infrastructure and cleanup

`infrastructure.md` records the isolated networks and free ports. The database project used subnet `10.242.20.0/24`, port 5551; full-gate E2E used `10.242.21.0/24`, ports 15551/18041/15181. Scoped cleanup removed the tester DB container/network and retained its volume. The E2E script removed only its disposable E2E project resources. No unrelated resource was removed and no prune was run.

## Separate pre-existing intermittent observation

An earlier isolated run of the existing `test_chat_provider_timeout_and_cancellation_are_persisted_failures` exited 1 when `CancelledError` escaped during session setup after the turn became `running`. The unchanged focused suite later passed 17/17 and the unchanged full gate also passed; no product or test source was changed between the failure and passes. Preserve this as an intermittent chat cancellation defect for separate repair; it does not fail the exact candidate suites above. The original stack trace is preserved in `preexisting-chat-cancel-race.log`.

The exact required integration and full verification commands both passed on this SHA. Reviewer approval remains a separate gate and is not represented by this tester report.
