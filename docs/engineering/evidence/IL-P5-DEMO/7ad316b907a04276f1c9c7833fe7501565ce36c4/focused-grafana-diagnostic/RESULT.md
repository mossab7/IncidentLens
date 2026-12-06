# Focused Grafana browser diagnostic

- Exact candidate SHA: `7ad316b907a04276f1c9c7833fe7501565ce36c4` (detached clean worktree).
- Full focused command: `timeout --signal=TERM --kill-after=30s 600s ./scripts/test-grafana-e2e.sh`. Exit code: **0**.
- Run window: 2026-12-05T22:00:20Z–2026-12-05T22:01:11Z.
- The command used a temporary Docker CLI shim to pass `DEBUG=pw:api` and mount Playwright outputs. No repository source, test, or assertion was changed.
- Fresh Compose project: `incidentlens-grafana-367172-14437`; loopback dynamic ports Grafana `32809`, PostgreSQL `32808`; Compose-created `base` and `e2e` networks.
- Browser results from the captured terminal log: `grafana.spec.ts` 1/1 passed (4.8s); `grafana-states.spec.ts` 1/1 passed (1.3s); `grafana-outage.spec.ts` 2/2 passed (1.3s). Total: **4 Playwright tests passed**.
- The immediately preceding single-spec diagnostic also passed `grafana.spec.ts` 1/1 in 4.2s.
- Post-cleanup checks found no containers, networks, or volumes owned by this diagnostic project.
- Failure analysis: the earlier exact integrated full-gate attempt remains a real no-result hang/timeout with exit 137, but it was not reproduced by these focused runs. No Docker OOM event was observed, and kernel OOM evidence was unavailable. The specific cause remains **unresolved**; this does not establish an ordinary flaky test or a product defect.
- Raw debug output and Playwright report contain generated test credentials and remain only in `/tmp/incidentlens-grafana-suite-7ad-diag/`; they were not copied here.
