# IncidentLens product status

## RESUME

- Authoritative integration branch: `feat/phase2-planning` at `7ad316b907a04276f1c9c7833fe7501565ce36c4`.
- Latest verified release-doc candidate: `99d495f5c389ef88724c156b164362405cc2ad27`, based on 7ad; documentation-only and not integrated. Its metrics-only correction passed exact-SHA tester/reviewer checks. Those reports are preserved in the canonical state worktree at `docs/engineering/evidence/IL-P5-RELEASE-METRICS-RECONCILIATION/99d495f5c389ef88724c156b164362405cc2ad27/{tester/RESULT.md,reviewer/REPORT.md}`. This file refresh is a separate docs-only candidate and is pending its own exact-SHA acceptance.
- Current phase: Phase 1–5 product code, demo, and evaluation are integrated. Final release documentation/status and final acceptance are in progress.
- Active task: `IL-P5-PRODUCT-STATUS-REFRESH` is being updated from the current evidence. Parent `IL-P5-RELEASE-DOCS` is decomposing recovery children and awaits product-status refresh, then final docs integration/acceptance.
- Next action: finish and independently verify this status-document candidate; then squash the accepted documentation/evidence diff onto 7ad, confirm no executable paths changed, record final acceptance, and publish the integration branch best-effort.
- Open blockers: this product-status refresh and final release-doc integration/acceptance. Live external provider behavior and production deployment remain unverified; IncidentLens is not production-ready. The earlier Grafana gate exit 137 cause remains unresolved although the later exact full gate passed.
- Repair budgets: parent release-doc task remains exhausted at 2/2; metric reconciliation child completed at 0/1; this status refresh child is 0/1. All other historical repair counters and rejected candidates remain recorded in `tasks.json`/`PROGRESS.md` without resets.
- Latest full product gate: `timeout --signal=TERM --kill-after=30s 1200s ./scripts/verify.sh` passed exit 0 on exact product SHA `7ad316b907a04276f1c9c7833fe7501565ce36c4` at 2026-12-05T22:10:29Z–22:19:46Z. See [gate evidence](evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/post-integration-attempt-2/RESULT.md).
- Clean-clone local demo: exact docs candidate `04800748a100f740b9f1237a12c7abeef0c8d286`; README workflow, seven-scenario Playwright, telemetry/model outage cases, and scoped cleanup passed. See [clean-clone evidence](evidence/IL-P5-RELEASE-DOCS/04800748a100f740b9f1237a12c7abeef0c8d286/clean-clone-default/RESULT.md).
- Implementation completion: 16/16 mandatory requirements (100%) on the verified release-doc candidate 99d; R-16 is implemented and verified but not integrated.
- Verified integration completion: 15/16 mandatory requirements (93.75%) on accepted branch 7ad. The integration branch does not yet contain R-16. Recommended R-17/R-18 are accepted and integrated.

## Requirement matrix

| ID | Requirement | Class | Status | Evidence |
|---|---|---|---|---|
| R-01 | Compose API, worker, PostgreSQL/pgvector and frontend | Mandatory | ACCEPTED_INTEGRATED | Phase 1 `cf394aff`; full gate |
| R-02 | Backend foundation, workspace auth, incidents, readiness and metrics | Mandatory | ACCEPTED_INTEGRATED | Phase 1 `cf394aff`; auth `72667d1` |
| R-03 | Alertmanager ingestion, deduplication and incident lifecycle | Mandatory | ACCEPTED_INTEGRATED | Phase 1 `cf394aff`; lifecycle regressions |
| R-04 | Persistent investigation loop, bounded tools and evidence | Mandatory | ACCEPTED_INTEGRATED | Phase 3 tools `e2ef0f4` |
| R-05 | Live investigation UI over replayable SSE | Mandatory | ACCEPTED_INTEGRATED | Phase 1 Compose browser workflow; Phase 4 UI `3547bd2` |
| R-06 | Full unit, integration, browser and CI verification | Mandatory | ACCEPTED_INTEGRATED | Phase 1 recovery `cf394aff`; current full gate at 7ad |
| R-07 | SSRF-safe Prometheus and Loki adapters | Mandatory | ACCEPTED_INTEGRATED | Phase 2 `a799902` |
| R-08 | Knowledge ingestion, provenance and embedding versioning | Mandatory | ACCEPTED_INTEGRATED | Phase 2 `a799902`; retrieval evidence `165fc04` |
| R-09 | Workspace-scoped lexical, vector and hybrid retrieval | Mandatory | ACCEPTED_INTEGRATED | Phase 2 `a799902`; benchmark `165fc04` |
| R-10 | Schema-validated investigation tools and evidence-backed findings | Mandatory | ACCEPTED_INTEGRATED | `e2ef0f4`; independent review/gate |
| R-11 | Deterministic, OpenAI-compatible and Ollama decision providers with bounded deadlines | Mandatory | ACCEPTED_INTEGRATED | `2a13c74`; full gate |
| R-12 | Operational UI, accessibility/responsive states and reconnect/replay | Mandatory | ACCEPTED_INTEGRATED | UI acceptance `3547bd2`; full gate |
| R-13 | Production auth, workspace isolation, resource limits and security regressions | Mandatory | ACCEPTED_INTEGRATED | Auth `72667d1`, isolation `91f70cd`, limits `bb201f9`; gate `083dc05` |
| R-14 | Seven-scenario instrumented demo and reset | Mandatory | ACCEPTED_INTEGRATED | Exact accepted demo SHA `7ad316b`; [gate evidence](evidence/IL-P5-DEMO/7ad316b907a04276f1c9c7833fe7501565ce36c4/post-integration-attempt-2/RESULT.md) |
| R-15 | Reproducible retrieval and deterministic investigation-quality evaluation | Mandatory | ACCEPTED_INTEGRATED | Retrieval `165fc04`; findings evaluator `f453feee` |
| R-16 | Accurate release docs and clean-clone deployment acceptance | Mandatory | VERIFIED_UNINTEGRATED | Exact release-doc [tester](evidence/IL-P5-RELEASE-DOCS/04800748a100f740b9f1237a12c7abeef0c8d286/tester/RESULT.md), [reviewer](evidence/IL-P5-RELEASE-DOCS/04800748a100f740b9f1237a12c7abeef0c8d286/reviewer/REPORT.md), and [clean-clone result](evidence/IL-P5-RELEASE-DOCS/04800748a100f740b9f1237a12c7abeef0c8d286/clean-clone-default/RESULT.md); metric-only correction at `99d` is separately tester/reviewer approved |
| R-17 | Persisted chat and safe Grafana discovery | Recommended | ACCEPTED_INTEGRATED | Chat/Grafana `454fee7`; full gate |
| R-18 | Expanded roles and self-monitoring dashboard | Recommended | ACCEPTED_INTEGRATED | Roles/dashboard `0dc7df4`; integrated gate `5361802` |

## Release limitations

The demo and clean-clone run use local PostgreSQL, Prometheus, Loki and a deterministic decision provider. They do not verify live external LLM/model quality. Production identity issuance, SSO, token rotation and login UI are not provided; the deployment owner must supply a trusted identity and credential-delivery boundary. The checked-in Compose configuration is for development, testing and demonstrations. Production topology, secret management, SLOs, backups/restore and scale testing remain unverified. Do not describe the product as production-ready.
