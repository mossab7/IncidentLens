# IncidentLens product status

## RESUME

- Authoritative integration branch: `feat/phase2-planning`.
- Latest accepted product SHA: 91f70cdedad0c3934a8e74024dc561ae80a1291c; integration branch HEAD is 9d7ee8831f9cb71c812dc90384e9bb648b1c655d (documentation/state only since that product merge).
- Current candidate: 76732da3598e4394edae0bf5abac0df7c5115f1a on fix/p3-chat-cancel-persistence-clean; clean reconstruction from d4d5de0, exact-SHA independent testing/review pending. Rejected cd381 and superseded 0565747 are not included.
- Current phase: Phase 4 security and UI delivery, with a narrow Phase 3 chat cancellation defect fix in verification.
- Active task: IL-P3-CHAT-CANCEL-RACE, repair cycle 1 candidate frozen; independent exact-SHA gates pending.
- Next executable action: collect exact-SHA independent tester/reviewer results for 76732da; integrate only if both approve, then continue IL-P4-UI before security limits.
- Open blockers: reviewer finding on final-transaction cancellation is addressed in candidate but unverified independently. IL-P4-UI and security limits remain pending.
- Remaining repair budgets: isolation 2/3; auth 1/3; chat cancellation 2/3. Infrastructure recovery for chat task is 2/3 used, one attempt remains. Other counters are in state/tasks.json.
- Evidence: `docs/engineering/evidence/IL-P4-SECURITY/`; rejected-candidate tester log at `/tmp/incidentlens-p4-isolation-tester-b4a5c07/.../run.log`; reviewer report in the preserved shared-checkout evidence directory noted in PROGRESS.md.
- Baseline: no `docs/requirements/` directory exists in the recovered repository. The fixed inventory below maps the original mandatory and recommended rows in `docs/ROADMAP.md` and `docs/engineering/ROADMAP.md`; no scope has been promoted or downgraded.

Implementation completion: **68.8% (11/16 mandatory requirements fully implemented)**. Verified integration completion: **68.8% (11/16 mandatory requirements accepted and integrated)**. Partial work does not count as complete; optional recommendations are excluded.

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
| R-08 | Knowledge ingestion, chunking, provenance and embedding versioning | Mandatory | ACCEPTED_INTEGRATED | Phase 2 integration `a799902`; real PostgreSQL |
| R-09 | Workspace-scoped lexical, vector and hybrid retrieval with reproducible evaluation | Mandatory | ACCEPTED_INTEGRATED | Phase 2 `a799902`; retrieval report/evidence `165fc04` |
| R-10 | Bounded schema-validated tools and evidence-backed findings | Mandatory | ACCEPTED_INTEGRATED | `e2ef0f4`; independent review and integrated gate |
| R-11 | OpenAI-compatible/Ollama decision providers with deterministic mode and bounded deadlines | Mandatory | ACCEPTED_INTEGRATED | `2a13c74`; independent review and full gate |
| R-12 | Complete operational UI, responsive/accessibility states and replay/reconnect | Mandatory | NOT_STARTED | `IL-P4-UI` pending |
| R-13 | Production auth, tenant isolation, limits and security regressions | Mandatory | PARTIALLY_IMPLEMENTED | Auth accepted at `72667d1`; isolation candidate rejected at `b4a5c07`; limits pending |
| R-14 | Reproducible instrumented demo with scenarios and reset | Mandatory | NOT_STARTED | `IL-P5-DEMO` pending |
| R-15 | Retrieval and deterministic investigation-quality evaluation with limitations | Mandatory | PARTIALLY_IMPLEMENTED | Retrieval accepted; investigation finding/citation evaluation remains |
| R-16 | Clean-clone README, deployment, troubleshooting and final release documentation | Mandatory | NOT_STARTED | `IL-P5-RELEASE-DOCS` pending; intentionally deleted README remains untouched |
| R-17 | Persisted chat and safe Grafana discovery | Recommended | PARTIALLY_IMPLEMENTED | Chat/Grafana were accepted; a reproducible chat worker cancellation race is tracked as `IL-P3-CHAT-CANCEL-RACE` pending repair. |
| R-18 | Expanded roles and self-monitoring dashboard | Recommended | NOT_STARTED | `IL-P4-ROLES-DASHBOARD` pending; not a mandatory release blocker |
