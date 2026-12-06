# IncidentLens production readiness

**Snapshot:** 2026-12-01 20:07 UTC
**Integration branch:** feat/phase2-planning
**Branch SHA at snapshot:** 9ae981f236b569a139974c84573125faee42916d
**Status:** Incomplete; not production ready.

**State note:** The RESUME block in PRODUCT_STATUS.md is stale. Current branch, candidate, task, and verification status are taken from tasks.json and RESUME_CHECKPOINT.md; the requirement matrix provides the completion denominator.

## What is in place

The accepted product includes the Phase 1 incident and alert workflow, workspace authorization and isolation, observability providers, PostgreSQL/pgvector knowledge retrieval, bounded AI investigation tools with evidence-backed findings, persisted investigation/chat functionality, Grafana integration, and security hardening. Retrieval and investigation-quality evaluations are integrated.

The latest successful full integration gate was the command timeout 1200 ./scripts/verify.sh at 083dc05abeb8d81d5afe476d7f9fcdf742c21506 (exit 0): 113 unit tests, 59 PostgreSQL integration tests, 3 Compose Playwright E2E tests, plus frontend, static, Compose, and workflow checks. This predates the current Compose readiness candidate.

The task registry records **13 of 16 mandatory requirements accepted and integrated (81.3%)**. R-12, the complete operational UI, is partial; R-14, the reproducible demo, and R-16, final release documentation, are not started.

## What still blocks production readiness

1. **Integrate and verify fresh database startup.** Candidate 421274eeab05878f0c8064612420cbf73eb3810b changes the Compose PostgreSQL healthcheck to wait for TCP readiness. Independent review approved it and an exact-SHA full verification passed (exit 0, 113 unit, 59 PostgreSQL, 3 Compose browser tests). It is still unintegrated; its post-integration full gate remains pending. Evidence is in docs/engineering/evidence/IL-INFRA-DB-READINESS/421274eeab05878f0c8064612420cbf73eb3810b/.

2. **Finish and reverify the operational UI.** Investigation history, details, live progress, evidence, and the late-SSE selection regression have a preserved candidate, but it is not accepted. Reconstruct it on the corrected integration base and obtain fresh independent full testing and review. Then complete the remaining knowledge/runbook management, accessibility, responsive/theme, and browser-workflow requirements.

3. **Deliver the reproducible demo.** Add the documented deterministic incident scenarios and reset flow, then exercise the primary journey through the actual frontend and backend.

4. **Complete release and deployment documentation.** The root README.md is title-only. Write accurate setup, configuration, migration, deployment, test, troubleshooting, security-boundary, and limitation instructions, then verify them from a clean checkout. Do not claim production readiness or real external-model validation without evidence.

## Deployment and publication

Compose and the application have passed prior verification, but fresh-database startup has not yet passed its post-integration gate. A clean-clone deployment following a complete README has not been verified. The draft PR remains unmerged.

The accepted integration snapshot was pushed to origin/feat/phase2-planning at d55f89e7431b34c3ae69eb31596c53032e0e504e; local commits after that are documentation and checkpoint updates. main remains unchanged. No unapproved candidate was published.

## Resume order

Follow docs/engineering/RESUME_CHECKPOINT.md: integrate and post-verify the approved Compose fix with separate base and E2E networks; rebuild and independently accept the UI candidate on that corrected base; finish the remaining mandatory UI work; then complete the demo and release documentation. Evaluation and role-dashboard tasks retain their registry status; the dashboard is optional.
