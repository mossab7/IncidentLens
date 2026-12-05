# Independent review — IL-P4-UI-INVESTIGATIONS

- Result: **CHANGES_REQUIRED**
- Candidate: `364b22d05d1bae40573bf139dc3da727136663b6`
- Base: `e2561025287789aa9237af1334f121689dbce552`
- Reviewed: 2026-12-01
- Scope: read-only review of the exact base-to-candidate diff, prior review finding, task acceptance criteria, UI state/callback handling, and Playwright specs. No tests were executed during this review.

## Finding

### [P2] Add deterministic coverage for a late event-stream response after selection changes

The prior P1 stale-selection race is addressed in the implementation: `openIncident`, `openInvestigation`, `investigate`, and `closeIncidentDetails` increment `selectionGeneration` and abort `stream.current` and `chatStream.current`; event, detail, history, chat, and citation callbacks check the selected generation/ID before writing state (`frontend/src/main.tsx:206-237, 252-317, 320-350, 352-390, 399-495, 497-514`). The new `selection-races.spec.ts` drives real API responses and covers delayed detail GET, delayed chat POST, and delayed citation evidence GET.

However, it does not exercise an old investigation SSE response/event arriving while the user switches selection. In the detail scenario the old detail GET is held before `openInvestigation` can establish an SSE connection. The other scenarios wait for the selected stream to reach its terminal event before the delayed chat/citation request, so those old event streams are already closed. The event-ID assertions therefore only confirm the new investigation's existing event list remains unchanged; they do not establish that a prior stream is aborted or that a late prior event is ignored after navigation.

**Required correction:** extend the deterministic real-Compose race regression to establish an actual event stream for investigation A, hold delivery of a real SSE response/event, switch to investigation B, release/complete the prior response, and assert that A's event IDs/content do not appear in B. Also assert the prior stream is cancelled or otherwise fenced. Keep the real backend response; do not replace SSE with fabricated payloads.

## Other reviewed areas

- The generation-token and abort changes address the original stale detail/chat/citation concern by inspection.
- The history/detail/replay Playwright test uses real HTTP APIs, disconnects with a cursor, verifies replay ordering/deduplication, and renders persisted finding/evidence/provenance.
- The prior chat, incident, and Phase 1 browser flows remain in the suite; selectors are narrowed without dropping those tests.
- The clean candidate is based on the accepted product base and does not include rejected candidate ancestry.

This is a coverage finding, not a claim of a demonstrated product defect. The candidate should not be approved until the stale-event case is verified on a new exact SHA.
