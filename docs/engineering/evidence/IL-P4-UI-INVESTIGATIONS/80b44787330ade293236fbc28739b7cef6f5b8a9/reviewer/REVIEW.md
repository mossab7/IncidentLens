# Independent review — IL-P4-UI-INVESTIGATIONS

- Result: **APPROVED**
- Candidate: `80b44787330ade293236fbc28739b7cef6f5b8a9`
- Tree: `53940846c82ded76def6d936e20a1d1ff968fcaf`
- Base: `e2561025287789aa9237af1334f121689dbce552`
- Reviewed: 2026-12-01 19:32 UTC
- Review method: read-only source and diff inspection in a separate review execution. No test command was run by this reviewer; tester evidence is required separately.

## Scope and acceptance review

Compared the candidate diff to the accepted base and the task's criteria in `docs/engineering/state/tasks.json` (history pagination, persisted detail/finding and provenance, real SSE replay/reconnect, accessible loading/error states, and real Compose Playwright coverage). Candidate is a direct child of the accepted base and has no rejected candidate in its ancestry.

The UI uses the workspace-scoped history API and presents status, timestamps, tool-call count, paginated history, persisted findings, hypotheses and uncertainty, recommendations, evidence IDs and provenance (`frontend/src/main.tsx:171-203, 580-620`). Investigation event handling parses structured frames, ignores malformed/duplicate/old event IDs, orders retained events, uses `Last-Event-ID` on reconnect, refreshes persisted investigation state on terminal events, and reports connection/failure states (`frontend/src/main.tsx:81-96, 260-318, 594-601`). The real Compose browser flow verifies history, a persisted finding, an actual SSE disconnect/reconnect and replay ordering/deduplication (`frontend/e2e/investigations.spec.ts:5-114`).

The prior stale-selection correctness finding is addressed with selection generations and selected-ID checks around detail, history, investigation, chat, citation, and event callbacks; changing selection aborts old event and chat streams (`frontend/src/main.tsx:130-133, 171-203, 206-238, 252-350, 399-455, 497-514`). The new regression for the prior late-SSE coverage finding proxies an actual authenticated backend SSE event, holds its bytes, switches from investigation A to B, waits for browser cancellation, releases the buffered frame, and asserts that A event IDs/content are absent from B (`frontend/e2e/selection-races.spec.ts:93-144, 215-350`). It also retains real-response delayed detail, chat, and citation race coverage (`frontend/e2e/selection-races.spec.ts:5-91`).

## Findings

No blocking or non-blocking findings against this candidate.

The bearer token in the frontend remains the existing documented local demo token from the accepted base; this review does not treat it as production authentication or as a new security property. This source review is not a security audit.

## Verification distinction

This is an independent code review, not test evidence. The candidate must not be considered accepted until the independent tester records commands, exit codes, exact SHA, and durable logs for the required real Compose/browser and full verification gates.
