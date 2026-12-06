# Independent review — IL-P4-SEC-LIMITS

- Result: **CHANGES_REQUIRED**
- Candidate: `302b8de3d3728b83abd4aa60cbea7080302b1b83`
- Base: `e2561025287789aa9237af1334f121689dbce552`
- Reviewed: 2026-12-01
- Scope: read-only review of the exact base-to-candidate diff, durable task criteria, ASGI body middleware, alert validation, workspace admission, rate-limit service/model/migration, tests, and scoped E2E project override. No tests were executed during this review.

## Finding

### [P1] Charge the Alertmanager quota before validating an authenticated payload

`alertmanager_webhook` validates the alert list, count, object shapes, label count, per-key/per-value UTF-8 sizes, and aggregate byte size before resolving the token-mapped workspace and calling `enforce_workspace_limits` (`backend/app/main.py`, `alertmanager_webhook`, approximately lines 381–432). Any request with a valid Alertmanager token but a well-formed JSON payload that violates these limits returns 422 without incrementing that workspace's `alertmanager` counter. Repeated authenticated oversized/over-limit requests can therefore bypass the stated 60 requests/minute Alertmanager quota.

Resolve the token-mapped workspace and consume the shared Alertmanager counter immediately after token authentication, before payload validation or alert processing. Preserve the whole-payload validation-before-write behavior. Add an HTTP regression showing authenticated rejected payloads consume the shared quota while creating no incidents or receipts; invalid credentials must still create no counter rows.

## Other reviewed areas

- The request-body middleware rejects declared or streamed bodies above 1 MiB before FastAPI parsing and limits buffering to the configured cap.
- The counter table uses a fixed route-class check and `(workspace_id, route_class)` primary key; the upsert stores shared counters in PostgreSQL and saturates at limit+1.
- General and expensive counters are updated within one session transaction; the workspace admission path locks the workspace before counting/inserting.
- The migration adds the bounded table and the lifecycle test now includes it.
- The added aggregate label regression constructs valid individual 128-byte keys/512-byte values whose aggregate exceeds 16 KiB, sends it through HTTP, and asserts rejection plus no partial incident/receipt writes.
- The E2E script project override preserves the existing default while allowing scoped runs.

No other blocking finding was identified by this read-only review. This review is not test evidence; the clean candidate's full gate remains required.
