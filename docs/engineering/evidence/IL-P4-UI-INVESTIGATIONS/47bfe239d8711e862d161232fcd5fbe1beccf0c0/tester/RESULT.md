# Independent tester result

Candidate: `47bfe239d8711e862d161232fcd5fbe1beccf0c0`
Result: **FAIL** (required browser coverage did not pass)
Tester worktree: `/tmp/incidentlens-p4-ui-investigations-r5-tester-47bfe239`
Isolation: Compose project `incidentlens-r5-independent`; DB/API/frontend ports 55641/18041/15141; isolated network subnet `10.32.222.0/24`.

## Evidence

- `timeout 1200 ./scripts/verify.sh`: exit 2, 2026-12-03T10:20:10Z–10:21:10Z (`full-verify.log`, `full-verify.meta`, `full-verify.exit`). Ruff formatting/lint, mypy, and 113 backend unit tests passed. PostgreSQL integration finished 58 passed, 1 failed: `test_general_fixed_window_is_shared_atomic_and_saturates_at_quota` observed 121 HTTP 200 responses where 120 were expected; `make test-integration` exited 2. The full gate stopped there, so later gates are not represented as passed.
- `timeout 600 ./scripts/run-e2e.sh`: exit 1, 2026-12-03T10:21:28Z–10:22:37Z (`compose-playwright.log`, `compose-playwright.meta`, `compose-playwright.exit`). Six of seven real Compose Playwright tests passed. The sole failure was the new loading assertion at `frontend/e2e/investigations.spec.ts:48`: `getByRole('status', { name: 'Loading investigation details…' })` matched no element. The actual UI renders a `role="status"` paragraph whose text is not an accessible name; the assertion must query the status role and assert its text. The real held-SSE selection-race regression passed in this run.
- `focused-browser.*`: exit 130; interrupted and not counted as a result.
- `cleanup.meta`: task-owned Compose containers, volume, and network cleanup completed with exit 0.

The candidate is not accepted. This evidence does not establish whether the independent rate-limit integration failure is a product defect or a load-sensitive test failure; reproduce/diagnose it on a later full gate. No verification result is fabricated or omitted.
