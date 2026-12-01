# IncidentLens product status

## RESUME

- Authoritative integration branch: `feat/phase2-planning`.
- Latest accepted product SHA: e2561025287789aa9237af1334f121689dbce552 on `feat/phase2-planning` (history API integration; post-integration full gate passed).
- Current candidates: none approved. UI `8d6de44e3feac63cd3c98f18ff1e940f1d50d4eb` and security `32cb38babe795ad9b0c5469e2c402d2063f9dd8b` is rejected; clean recovery candidate `302b8de3d3728b83abd4aa60cbea7080302b1b83` awaits gates. UI repair after review rejection is in progress. History API candidate `d7a4b4b66cc200db4b0ca86e8f2889bfd69a2de7` is accepted at integration SHA `e2561025287789aa9237af1334f121689dbce552`.
- Current phase: Phase 4 operational UI and remaining security hardening.
- Active tasks: IL-P4-UI-INVESTIGATIONS late-SSE regression full gate after security tester; IL-P4-SEC-LIMITS approved candidate integration/post-gate.
- Next executable action: freeze each candidate and obtain independent exact-SHA testing and review; integrate only accepted candidates.
- Open blockers: operational UI, reproducible demo and clean-clone release documentation remain incomplete.
- Remaining repair budgets: isolation 2/3; auth 1/3; chat cancellation repair budget fully consumed (task complete); chat infrastructure recovery 0/3 remaining (all attempts used; scoped networks/config now work). Other counters remain in state/tasks.json.
- Evidence: `docs/engineering/evidence/IL-P4-SECURITY/`; rejected-candidate tester log at `/tmp/incidentlens-p4-isolation-tester-b4a5c07/.../run.log`; reviewer report in the preserved shared-checkout evidence directory noted in PROGRESS.md.
- Baseline: no `docs/requirements/` directory exists in the recovered repository. The fixed inventory below maps the original mandatory and recommended rows in `docs/ROADMAP.md` and `docs/engineering/ROADMAP.md`; no scope has been promoted or downgraded.

Implementation completion: **81.3% (13/16 mandatory requirements fully implemented)**. Verified integration completion: **81.3% (13/16 mandatory requirements accepted and integrated)**. Partial work does not count as complete; optional recommendations are excluded.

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
