# Independent Review — IL-P4-UI-INVESTIGATIONS

- Candidate: `3baebb4c14a3fdf803c8fe9eedc30dd4cbd06612`
- Base: `a1274a5ca8eee447ccaf62feb98317ca74fa62aa`
- Review type: independent source and test-diff review; no tests executed.
- Result: **CHANGES_REQUIRED**

## Checks performed

- **VERIFIED:** Candidate exists and is based on the specified base. `git merge-base --is-ancestor a1274a5ca8eee447ccaf62feb98317ca74fa62aa 3baebb4c14a3fdf803c8fe9eedc30dd4cbd06612` returned 0.
- **VERIFIED:** None of the rejected/recovery candidates `8d6de44e3feac63cd3c98f18ff1e940f1d50d4eb`, `2661bf2da474ec2dfe1a96a3cc21ff8bfa39ae63`, `364b22d05d1bae40573bf139dc3da727136663b6`, `2f39a85fe4ac2acfdbe902429839471a64d0e338`, or `80b44787330ade293236fbc28739b7cef6f5b8a9` is an ancestor of the candidate (each `git merge-base --is-ancestor <rejected> <candidate>` returned 1).
- **ASSESSED:** `frontend/src/main.tsx` adds persisted history pagination, fetching real investigation details, structured finding/evidence rendering, event ordering/deduplication, Last-Event-ID reconnect, and selection-generation guards. The guards are also exercised in `frontend/e2e/selection-races.spec.ts`, including the held real backend SSE event released after switching investigations.
- **ASSESSED:** `frontend/e2e/investigations.spec.ts` covers real Compose history/detail and HTTP event replay; the diff also retains chat and Grafana UI flows. This review does not establish execution results for these tests.

## Required change

### P1 — Investigation detail fetch failure is invisible and has no loading state

`frontend/src/main.tsx:320-348` clears `investigation` before requesting `/api/v1/investigations/{id}`. On failure, it sets `findingError`, but the only rendering of `findingError` is nested inside the `{investigation && ...}` section at `frontend/src/main.tsx:593-600`. Consequently, when a history item's detail request fails, the investigation panel is absent and the error is never rendered. During the request there is also no investigation-specific loading indicator, so opening a history row appears to do nothing until the request completes.

Render an accessible loading state while opening the detail and a visible, retryable error state when the request fails, outside the conditional that requires a populated `investigation`. Add a regression for failed investigation-detail GET and verify the loading/error/retry states.

## Scope notes

- Workspace authorization is enforced by the backend API; the UI calls the workspace-scoped incident history route and the investigation detail route. This source review did not perform a security audit or independently validate backend authorization.
- Accessibility and responsive styling were inspected statically; no automated accessibility audit or browser execution was performed in this review.
- No verification command was run, so this report makes no test-pass claim. Independent tester evidence must be collected separately against this exact SHA.
