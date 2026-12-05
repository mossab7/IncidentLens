# Fixed-window quota failure diagnosis

**Classification:** INDETERMINATE; minute-boundary-sensitive test is the leading hypothesis, not proven.
**Observed candidate:** `47bfe239d8711e862d161232fcd5fbe1beccf0c0`.
**Independent run:** `docs/engineering/evidence/IL-P4-UI-INVESTIGATIONS/47bfe239d8711e862d161232fcd5fbe1beccf0c0/tester/full-verify.log`.

The failed integration test `tests/integration/test_security_limits.py::test_general_fixed_window_is_shared_atomic_and_saturates_at_quota` submitted 125 concurrent requests and observed 121 HTTP 200 responses where it expected 120. The run spanned `2026-12-03T10:20:10Z` through `10:21:10Z`.

Inspection of `backend/app/rate_limits.py::enforce_workspace_limits` shows PostgreSQL computes the window using `date_trunc('minute', clock_timestamp())`; a unique-key `INSERT .. ON CONFLICT DO UPDATE` serializes counter updates and saturates them at `limit + 1`. The test assumes all requests fall in one database minute, but it does not establish that condition. If the request burst crosses a minute boundary, 121 successes and 4 rejections can be valid. The observed total alone does not prove an over-admission defect.

The accepted security contract in `docs/engineering/state/tasks.json` (IL-P4-SEC-LIMITS) requires a shared PostgreSQL fixed window with a 120-request general quota, 429 responses with Retry-After, one counter row per workspace/class, and correct concurrent admission across API instances.

## Required diagnosis and recovery

- Record database server minute and elapsed duration before/after the concurrent burst, all response statuses, and the persisted window/count.
- Reproduce multiple bursts wholly within one minute and a deliberate boundary-crossing burst.
- A same-window counter above `limit + 1` or more than 120 successful same-window admissions indicates a product defect. If same-window saturation is correct and only a boundary-crossing batch differs, the test has an invalid timing assumption.
- Make the test deterministic without reducing concurrency or raising quota. Keep a separate explicit boundary-reset regression. Avoid global DB clock patching unless its scope is safely test-only.
- Rerun focused real-PostgreSQL coverage and the complete verification gate; preserve exact commands, SHAs, exits, and logs.

Architect agent performed source inspection only; no tests were run and no product behavior was changed.
