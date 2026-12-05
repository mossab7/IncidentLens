# Independent review — IL-P4-SEC-LIMITS

- Result: **APPROVED**
- Candidate: `2672c174833b8de9e221bc2c68552ebc632198a8`
- Base: `e2561025287789aa9237af1334f121689dbce552`
- Reviewed: 2026-12-01
- Scope: read-only inspection of the exact base-to-candidate diff, task criteria, middleware, auth dependencies, rate-limit service/model/migration, alert and investigation routes, and tests. No tests were run as part of this review.

## Findings

No blocking correctness, security, maintainability, or coverage findings in the reviewed candidate.

- Confirmed this clean candidate has no rejected candidate in its ancestry (including `32cb38b`, `302b8de`, and `c0fdd874`).
- The ASGI body middleware checks declared `Content-Length`, counts streamed chunks, rejects above 1 MiB before JSON parsing, and does not buffer more than the configured cap. The unit/integration tests cover declared and chunked oversize cases.
- Alertmanager resolves the token-mapped workspace and consumes the `alertmanager` quota before payload validation. It validates the entire batch before applying alerts. The tests cover individual UTF-8 field limits, an aggregate 20,480-byte label payload whose individual keys/values remain within limits, quota consumption for rejected authenticated requests, rejection of invalid credentials without counters, and zero incident/receipt writes.
- Investigation admission locks the workspace row before counting queued/running investigations and inserting; the HTTP concurrency test proves the final workspace count is eight.
- General and expensive classes are updated together by PostgreSQL upserts. Alertmanager has its own class. The composite primary key and fixed route-class constraint bound storage to three rows per workspace. Upserts saturate at limit+1; database time supplies window and Retry-After calculations. Focused tests inspect concurrent quotas, reset behavior, bounded rows, and 429 headers.
- The new migration creates the counter table with workspace cascade, fixed route-class and nonnegative-count constraints, and is included in upgrade/downgrade/re-upgrade lifecycle assertions.
- The `INCIDENTLENS_E2E_PROJECT` override in `scripts/run-e2e.sh` preserves the prior default and allows separate Compose projects for verification.
- The focused tests add coverage for both findings on earlier candidates: aggregate label bytes and consuming the webhook quota before rejecting an authenticated payload.

## Verification status

This is code-review approval, not execution evidence. Independent exact-SHA tester evidence and the required full verification gate remain necessary before integration. The implementer reports a prior full gate on a tree containing the same changes, but that report does not replace testing of this exact clean SHA.
