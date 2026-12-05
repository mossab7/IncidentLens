# Independent review — IL-P4-SEC-LIMITS

- Result: **CHANGES_REQUIRED**
- Candidate: `32cb38babe795ad9b0c5469e2c402d2063f9dd8b`
- Base: `e2561025287789aa9237af1334f121689dbce552`
- Reviewed: 2026-12-01
- Scope: read-only inspection of the exact base-to-candidate diff, durable acceptance criteria, middleware, limiter/model/migration, route wiring, and tests. No tests were executed during this review.

## Finding

### [P1] Add an HTTP regression for the aggregate per-alert label-byte cap

`backend/app/main.py` correctly accumulates each alert's UTF-8 key and value sizes and rejects totals over 16,384 bytes (around lines 408–420). The tests in `tests/integration/test_security_limits.py::test_alertmanager_limits_reject_whole_payload_without_partial_writes` cover alert count, label count, oversized key and oversized value, and `test_alertmanager_accepts_utf8_label_byte_boundaries` covers individual key/value byte sizes. None constructs one alert whose individual labels are within their per-key/per-value limits but whose combined key/value bytes exceed 16 KiB. The aggregate check could be removed or miscounted without any current regression failing.

Add a real HTTP/PostgreSQL test with a payload under the 1 MiB body cap, at most 64 labels, every key/value within its individual byte cap, but aggregate label bytes above 16 KiB. Assert 422 and that no incidents or alert receipts were persisted. Prefer also checking the accepted edge at exactly 16 KiB if it can be constructed within the per-label and count caps.

## Reviewed implementation observations

- The body middleware counts actual ASGI body bytes and rejects declared or streamed oversize requests before invoking FastAPI; its unit/HTTP tests cover declared and chunked over-limit inputs.
- The rate counter primary key `(workspace_id, route_class)` and route-class check constraint bound storage to the three configured classes. PostgreSQL upserts serialize increments, saturate at limit+1, and return a DB-time-derived `Retry-After`; expensive dependencies increment general and expensive classes together before committing.
- The investigation admission flow locks the workspace row before counting queued/running investigations and inserting, serializing same-workspace admissions.
- Alertmanager tenant identity is derived from the configured token mapping, and input validation precedes the alert loop. The migration creates/drops the bounded counter table and lifecycle tests cover upgrade/downgrade/re-upgrade.
- `scripts/run-e2e.sh` adds a scoped project override while preserving the prior default, supporting isolated verification.

The code appears directionally correct for the recorded limits; the missing aggregate-label HTTP regression is a mandatory verification gap, so this candidate is not approved. No other blocking finding was identified by this review.
