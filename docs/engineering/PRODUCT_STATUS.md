# IncidentLens product status

## RESUME

- Authoritative integration branch: `feat/phase2-planning`.
- Latest accepted product SHA: 6cf5730a2cfebf43c4762dfc8f8df0a1904e501f on `feat/phase2-planning`; later progress commits are documentation/state only.
- Current candidate: d7a4b4b66cc200db4b0ca86e8f2889bfd69a2de7 (`feat/p4-ui-history-api`), independently approved and integrating; post-integration gate pending.
- Current candidate: none. Latest integrated product change is the incident workspace at `6cf5730`.
- Current phase: Phase 4 operational UI and remaining security hardening.
- Active task: IL-P4-UI-HISTORY-API, INTEGRATING; independent tester PASS and reviewer APPROVED for exact SHA `d7a4b4b` .
- Next executable action: run post-integration full gate; then implement investigation history/detail/live evidence UI.
- Open blockers: operational UI, security limits, demo, investigation evaluation, and release documentation remain incomplete.
- Remaining repair budgets: isolation 2/3; auth 1/3; chat cancellation repair budget fully consumed (task complete); chat infrastructure recovery 0/3 remaining (all attempts used; scoped networks/config now work). Other counters remain in state/tasks.json.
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
| R-12 | Complete operational UI, responsive/accessibility states and replay/reconnect | Mandatory | PARTIALLY_IMPLEMENTED | Incident workspace slice accepted at `6cf5730`; history API candidate `d7a4b4b` passed independent exact-SHA testing and review; post-integration gate pending. Investigation history/detail, knowledge, theme, and final UI tasks remain pending. |
| R-13 | Production auth, tenant isolation, limits and security regressions | Mandatory | PARTIALLY_IMPLEMENTED | Auth accepted at `72667d1`; isolation candidate rejected at `b4a5c07`; limits pending |
| R-14 | Reproducible instrumented demo with scenarios and reset | Mandatory | NOT_STARTED | `IL-P5-DEMO` pending |
| R-15 | Retrieval and deterministic investigation-quality evaluation with limitations | Mandatory | PARTIALLY_IMPLEMENTED | Retrieval accepted; investigation finding/citation evaluation remains |
| R-16 | Clean-clone README, deployment, troubleshooting and final release documentation | Mandatory | NOT_STARTED | `IL-P5-RELEASE-DOCS` pending; intentionally deleted README remains untouched |
| R-17 | Persisted chat and safe Grafana discovery | Recommended | ACCEPTED_INTEGRATED | Chat/Grafana and the cancellation persistence regression are integrated at `454fee7`. |
| R-18 | Expanded roles and self-monitoring dashboard | Recommended | NOT_STARTED | `IL-P4-ROLES-DASHBOARD` pending; not a mandatory release blocker |
