# Independent review — IL-P4-UI-INVESTIGATIONS

- Result: **CHANGES_REQUIRED**
- Candidate: `8d6de44e3feac63cd3c98f18ff1e940f1d50d4eb`
- Base: `e2561025287789aa9237af1334f121689dbce552`
- Reviewed: 2026-12-01
- Scope: read-only review of the exact base-to-candidate diff, task criteria, finding schema, incident/event API contracts, and Playwright regression source. No tests were executed as part of this review.

## Finding

### [P1] Guard asynchronous investigation and chat responses when the selected investigation changes

`openInvestigation` aborts the investigation event stream and clears chat state, but does not abort `chatStream.current` or invalidate callbacks associated with the previously selected investigation (`frontend/src/main.tsx:279-299`). `connectChat` continues to process the previous turn and, on its `completed` event, fetches and writes the previous investigation's citation evidence into the shared `citationEvidence` state (`frontend/src/main.tsx:327-365`). If a user opens another investigation before the old chat turn completes, evidence from the previous investigation can appear in the newly selected investigation panel.

There is a related race in `connectEvents`: terminal events asynchronously call `fetchInvestigation(item.id)`, which unconditionally writes the returned investigation into the shared selection state (`frontend/src/main.tsx:223-228, 258-267`). If navigation occurs while that request is pending, its late response can replace the currently selected investigation with stale details. `openIncident` also aborts only the event stream, not the chat stream (`frontend/src/main.tsx:190-209`).

**Required correction:** abort the prior chat stream whenever the selected incident/investigation changes and guard all event/detail/citation callbacks with an active investigation or request-generation token. Add a deterministic regression that switches investigations while an old detail/chat response is pending and proves no old finding, chat message, citation, or event can update the new selection.

## Acceptance review

- The candidate uses the paginated incident-scoped history route, keyset cursor, actual investigation detail GET, structured finding/evidence/citation rendering, and accessible status/error elements.
- The browser test source drives the real Compose API, disconnects/reconnects with `Last-Event-ID`, and checks replay ordering/deduplication and history/detail navigation.
- Existing chat/incidents browser selectors were adjusted to preserve their existing journeys; the code still preserves chat and Grafana controls.
- The async selection race above prevents approval until corrected and freshly verified/reviewed on a new exact SHA.

No other blocking findings were identified in the inspected diff.
