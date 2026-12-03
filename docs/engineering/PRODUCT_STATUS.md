# IncidentLens product status

## RESUME

- Authoritative integration branch: `feat/phase2-planning`.
- Latest accepted product code SHA: `d384ef06305ee612deea04199dde00ea89c79650`; status and evidence updates are documentation-only descendants of the accepted product code.
- Current phase: Phase 4 operational UI; no UI investigation candidate is accepted.
- Active recovery tasks: `IL-TEST-E2E-SPEC-ISOLATION` is in repair 1/2: reviewer rejected `82d6087` for port collisions, unbounded network creation, and subnet validation; repair implementer is in `/tmp/incidentlens-e2e-isolation-r1` while independent tester finishes. `IL-VERIFY-RATELIMIT-WINDOW-BOUNDARY` candidate `7066ec5` is pending real-PostgreSQL test after Compose resources free.
- Latest UI candidate: `3fff808965886041c71cf3b6d22db868aa7d559a`, reviewer APPROVED but focused Compose E2E failed; preserved unmerged. Prior candidate `47bfe239d8711e862d161232fcd5fbe1beccf0c0` independently failed E2E and full gate; evidence remains under `docs/engineering/evidence/IL-P4-UI-INVESTIGATIONS/`.
- UI repair counters: parent task exhausted at 3/3; distinct status-assertion recovery 0/2; candidate 3fff status/error/retry E2E passed locally, full suite still failing elsewhere; do not reset parent budget.
- Open blockers: isolate E2E specs from cumulative workspace quotas; make the quota integration test deterministic without weakening limits; rebuild and independently accept investigation history/detail/replay UI; complete remaining knowledge/runbook and accessibility/responsive requirements; deliver the deterministic demo; complete release documentation and fresh-clone verification.
- Latest accepted full gate: `timeout 1200 ./scripts/verify.sh` exit 0 on `d384ef0`, 113 unit, 59 PostgreSQL integration, 3 real Compose Playwright tests. This predates current UI changes. Evidence: `docs/engineering/evidence/IL-INFRA-DB-READINESS/d384ef06305ee612deea04199dde00ea89c79650/`.
- Mandatory completion remains 13/16 accepted/integrated (81.3%); R-12 partial, R-14 and R-16 not started. Optional recommendations remain excluded.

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
| R-12 | Complete operational UI, responsive/accessibility states and replay/reconnect | Mandatory | PARTIALLY_IMPLEMENTED | Incident workspace slice accepted at `6cf5730`; history API `d7a4b4b` passed independent exact-SHA testing/review and post-integration full gate at `e2561025`. Investigation history/detail, knowledge, theme, and final UI tasks remain pending. |
| R-13 | Production auth, tenant isolation, limits and security regressions | Mandatory | ACCEPTED_INTEGRATED | Production auth `72667d1`, workspace isolation `91f70cd`, and request limits integrated at `bb201f9`; integrated full gate passed at `083dc05` with 113 unit, 59 PostgreSQL integration, 3 Playwright E2E. Evidence `docs/engineering/evidence/IL-P4-SEC-LIMITS/2672c174833b8de9e221bc2c68552ebc632198a8/` |
| R-14 | Reproducible instrumented demo with scenarios and reset | Mandatory | NOT_STARTED | `IL-P5-DEMO` pending |
| R-15 | Retrieval and deterministic investigation-quality evaluation with limitations | Mandatory | ACCEPTED_INTEGRATED | Retrieval evidence at `165fc04`; strict deterministic investigation evaluator integrated at `f453feee` with independent tester/reviewer, full gate exit 0, targeted evaluator tests 18 passed, strict report.json passed. |
| R-16 | Clean-clone README, deployment, troubleshooting and final release documentation | Mandatory | NOT_STARTED | `IL-P5-RELEASE-DOCS` pending; intentionally deleted README remains untouched |
| R-17 | Persisted chat and safe Grafana discovery | Recommended | ACCEPTED_INTEGRATED | Chat/Grafana and the cancellation persistence regression are integrated at `454fee7`. |
| R-18 | Expanded roles and self-monitoring dashboard | Recommended | NOT_STARTED | `IL-P4-ROLES-DASHBOARD` pending; not a mandatory release blocker |
