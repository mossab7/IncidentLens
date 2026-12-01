# IL-P4-SEC-ISOLATION implementation evidence

- Candidate: `5c6d92fea837057dfdbd23fae9cb28bf4c1bf480`
- Parent: `1fe4348fa8f438b6a1a5e964fcd27490293f0e39`
- Source recovery: original rejected implementation `b4a5c078a4a07eae69affcc011a7c88d869d891c` was applied to the latest accepted integration, then repaired in this isolated branch. The rejected SHA itself is not an ancestor.
- Implementation: existing DB composite ownership constraints and migration retained; added actual TCP HTTP investigation SSE content isolation, actual chat SSE citation/cited-evidence isolation, explicit bearer workspace-selection attempts, and webhook token-authoritative tenant mapping with workspace-like payload and alert labels.
- Product code changes are limited to the existing model/migration and PostgreSQL HTTP integration tests. No production vulnerability was found by these regressions; no authorization behavior was changed.

## Commands and results

All commands executed 2026-12-01 UTC against candidate `5c6d92fea837057dfdbd23fae9cb28bf4c1bf480` before the evidence-only commit.

- `TEST_DATABASE_URL=<disposable PostgreSQL> PYTHONPATH=backend timeout 240 uv run pytest tests/integration/test_workspace_isolation.py tests/integration/test_sse_http.py tests/integration/test_chat_http.py tests/integration/test_auth_security.py -q` — exit 0, 17 passed. See `focused-postgres-http.log`.
- `uv run ruff check backend tests && uv run ruff format --check backend tests && uv run mypy backend` — exit 0; all checks passed, 64 files formatted, mypy 41 source files. See `static-checks.log`.
- `timeout 1200 ./scripts/verify.sh` — exit 0; 111 unit tests, 40 PostgreSQL integration tests, frontend lint/type/build, Compose config/build, agent workflow check, and 2 real Playwright E2E tests passed. See `full-verify.log`.
- `git diff --check`, `git diff --cached --check` — exit 0 before candidate commit.

## Isolated infrastructure

Disposable PostgreSQL used the task-owned Compose project `ilp4-sec-isolation-r1`, host port 5549, Docker subnet `10.242.18.0/24`. The E2E project used a separate subnet `10.242.19.0/24` and the repository E2E script's scoped ports. Temporary Compose overrides and a task-local Docker CLI wrapper are described in the supervisor execution transcript; they are under `/tmp`, not repository/global configuration. The full gate's E2E cleanup removed only its own containers, network, and disposable volume. The PostgreSQL test project was left for the supervisor/tester to reuse; no prune was run.

## Intermittent existing chat cancellation failure

A standalone run of existing test `tests/integration/test_chat_http.py::test_chat_provider_timeout_and_cancellation_are_persisted_failures` failed once at line 513: `CancelledError` escaped from `process_chat_one()` while entering `SessionLocal()` before the responder cancellation handler. The same full focused suite then passed 17/17, and `scripts/verify.sh` passed 40/40 integration tests without any change to chat service or that cancellation test. This is recorded as an intermittent pre-existing product defect, not treated as repaired by the later passes. See `preexisting-chat-cancellation-flake.log`; the supervisor owns separate follow-up.

Independent exact-SHA tester and reviewer results are pending. This candidate is not approved or integrated.
