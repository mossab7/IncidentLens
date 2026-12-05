# IncidentLens product status

## RESUME

- Authoritative integration branch: `feat/phase2-planning`.
- Latest accepted product tree: `5361802c207ca6e07911b546c782aced4f92ac0f`; roles/dashboard product commit `0dc7df40cddcbd8dd65dd504935f3df8085ffd3c`.
- Current phase: Phase 4 roles/dashboard is completed and integrated. Phase 5 demo is next; release documentation and clean-clone deployment remain outstanding.
- Active tasks: `IL-P5-DEMO-CURRENT-BASE-RECOVERY` is READY for architecture review; `IL-P5-DEMO` parent repair budget remains exhausted at 3/3; citation child repair count remains 1/2.
- Next action: define the clean current-base port from accepted SHA 5361802c, then recover the seven-scenario implementation while preserving the accepted role/auth/E2E code and all engineering state.
- Open blockers: no external blocker. The old demo candidate `cc2590c` is preserved but unaccepted; its diff deletes/rewrites task-state files and overlaps 21 accepted role/auth/E2E paths, so it cannot be merged wholesale.
- Repair budgets: roles original 3/3, current-base 2/2, final recovery 3/3 (completed); demo parent 3/3; demo citation child 1/2; new current-base recovery 0/2; release docs 1/2. No counters reset.
- Latest full gate: `timeout 1200 ./scripts/verify.sh` passed with exit 0 on integrated SHA `5361802c207ca6e07911b546c782aced4f92ac0f` at 2026-12-05T14:09:12Z–14:14:38Z. Evidence: `docs/engineering/evidence/IL-P4-ROLES-DASHBOARD-ACCEPTANCE-RECOVERY/5361802c207ca6e07911b546c782aced4f92ac0f/tester/`.
- Implementation completion: 14/16 mandatory requirements fully implemented (87.5%); R-14 is partial and R-16 is not implemented.
- Verified integration completion: 14/16 mandatory requirements accepted/integrated (87.5%). Recommended R-18 roles/dashboard is now accepted/integrated; recommended status remains outside the mandatory denominator.

## Requirement matrix

| ID | Original requirement | Class | Status | Evidence / note |
|---|---|---|---|---|
| R-01 | Compose platform starts API, worker, PostgreSQL/pgvector, and frontend | Mandatory | ACCEPTED_INTEGRATED | Phase 1 integration `cf394aff`; independent full gate |
| R-02 | Backend foundation, workspace auth, incident CRUD, readiness and metrics | Mandatory | ACCEPTED_INTEGRATED | Phase 1 integration `cf394aff`; auth hardening `72667d1` |
| R-03 | Authenticated Alertmanager ingestion, deduplication and incident lifecycle | Mandatory | ACCEPTED_INTEGRATED | Phase 1 integration `cf394aff`; lifecycle regressions |
| R-04 | Persistent investigation loop with deterministic tools and evidence | Mandatory | ACCEPTED_INTEGRATED | Phase 1 plus Phase 3 tools integration `e2ef0f4` |
| R-05 | Live UI follows investigations through SSE | Mandatory | ACCEPTED_INTEGRATED | Phase 1 integration `cf394aff`; real Compose browser flow |
| R-06 | Full Phase 1 unit, integration, browser and CI verification gate | Mandatory | ACCEPTED_INTEGRATED | Phase 1 recovery `cf394aff`; independent verification |
| R-07 | SSRF-safe Prometheus and Loki adapters | Mandatory | ACCEPTED_INTEGRATED | Phase 2 integration `a799902`; independent tests/review |
| R-08 | Knowledge ingestion, chunking, provenance and embedding versioning | Mandatory | ACCEPTED_INTEGRATED | Phase 2 integration `a799902`; retrieval evidence `165fc04` |
| R-09 | Workspace-scoped lexical, vector and hybrid retrieval | Mandatory | ACCEPTED_INTEGRATED | Phase 2 `a799902`; retrieval report/evidence `165fc04` |
| R-10 | Bounded schema-validated tools and evidence-backed findings | Mandatory | ACCEPTED_INTEGRATED | `e2ef0f4`; independent review and integrated gate |
| R-11 | OpenAI-compatible/Ollama decision providers with deterministic mode and bounded deadlines | Mandatory | ACCEPTED_INTEGRATED | `2a13c74`; independent review and full gate |
| R-12 | Complete operational UI, responsive/accessibility states and replay/reconnect | Mandatory | ACCEPTED_INTEGRATED | Investigation, knowledge, chat citation, theme/accessibility, history, and long-content child evidence; umbrella integrated at `3547bd2`, full gate passed |
| R-13 | Production auth, tenant isolation, limits and security regressions | Mandatory | ACCEPTED_INTEGRATED | Production auth `72667d1`, workspace isolation `91f70cd`, request limits `bb201f9`; integrated full gate `083dc05` |
| R-14 | Reproducible instrumented demo with scenarios and reset | Mandatory | IN_PROGRESS | Preserved old parent `cc2590c` is unintegrated; approved manifest/seed children remain; current-base reconstruction and real Compose/PostgreSQL/telemetry/browser acceptance pending |
| R-15 | Retrieval and deterministic investigation-quality evaluation with limitations | Mandatory | ACCEPTED_INTEGRATED | Retrieval evidence `165fc04`; evaluator `f453feee` with independent tester/reviewer and full gate |
| R-16 | Clean-clone README, deployment, troubleshooting and final release documentation | Mandatory | NOT_STARTED | `IL-P5-RELEASE-DOCS` remains blocked on accepted demo and clean-clone release workflow; README currently contains only the title and remains scheduled for release-doc work |
| R-17 | Persisted chat and safe Grafana discovery | Recommended | ACCEPTED_INTEGRATED | Chat/Grafana and cancellation persistence regression integrated at `454fee7` |
| R-18 | Expanded roles and self-monitoring dashboard | Recommended | ACCEPTED_INTEGRATED | Product squash `0dc7df4`; integrated full gate `5361802` exit 0; exact candidate review approved and candidate full gate passed |
