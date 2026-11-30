# Roadmap

Status legend: `todo`, `active`, `done`, `blocked`, `unverified`.

## Phase 0 — Preflight (`done with orchestration limitation recorded`)

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Repository and environment audit | MUST | Git, docs, tests, toolchains, ports, Docker and pgvector availability recorded | None | done |
| Living project docs | MUST | AGENTS, roadmap, progress, decisions, known issues, and architecture contract exist | Audit | done |
| Baseline and gap analysis | MUST | Actual commands/results and done/partial/missing assessment documented | Audit | done |

## Phase 1 — Walking skeleton

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Compose platform | MUST | API, worker, Postgres+pgvector, frontend start from a clean clone | P0 | done (recovery integration cf394af; full gate passed) |
| Backend foundation | MUST | Migration, readiness, correlation logs, metrics, workspace auth, incident CRUD | Compose | done (cf394af; full gate passed) |
| Alert ingestion | MUST | Authenticated Alertmanager webhook is idempotent and creates/deduplicates incidents | Backend | done (cf394af; full gate passed) |
| Investigation loop | MUST | Persistent/recoverable job runs deterministic provider through real tools/evidence pipeline | Backend | done (cf394af; full gate passed) |
| Live UI | MUST | User can authenticate and follow an investigation via SSE | API | done (cf394af; real Compose browser test passed) |
| Phase gate | MUST | Unit/integration/end-to-end full flow green and documented | All P1 tasks | done (cf394af; independent test/review passed) |

## Phase 2 — Integrations and knowledge

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Prometheus/Loki adapters | MUST | SSRF-safe URLs, timeouts/retries/error normalization/capability discovery covered by tests | P1 | done (a799902; independent test/review passed) |
| Knowledge ingestion | MUST | Markdown/text validation, chunking, provenance and embedding versioning persist | DB | done (a799902; independent test/review passed) |
| Hybrid retrieval | MUST | pgvector + FTS + RRF with reproducible Recall@K/MRR evaluation | Knowledge | done (a799902; 18 real-DB integration tests passed) |

## Phase 3 — Investigation depth

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Bounded tools and findings | MUST | All specified tools, schemas, timeouts, provenance, contradiction/unknown tracking | P2 | done (e2ef0f4; independent test/review and integrated gate passed) |
| LLM providers | MUST | OpenAI-compatible and Ollama modes; deterministic CI/demo mode | Tool loop | done (2a13c74; cumulative deadline, 22 real PostgreSQL integrations, full gate and independent review passed) |
| Chat and Grafana | SHOULD | Streaming chat plus Grafana links/discovery | P3 core | planned; decomposed into workspace-safe chat and configured Grafana discovery tasks |

## Phase 4 — Frontend and hardening

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Complete operations UI | MUST | Required pages, themes, responsive/accessibility and SSE replay/reconnect | P3 | planned; architecture criteria recorded in engineering progress |
| Security and limits | MUST | Isolation/security/rate/resource regression coverage | P3 | planned; production auth boundary and limit gaps identified |
| Expanded roles and dashboard | SHOULD | Roles beyond owner/member and self-monitoring Grafana dashboard | P4 core | todo |

## Phase 5 — Demo, evaluation, documentation

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Reproducible demo | MUST | Instrumented services, seven documented scenarios, seeds/reset, deterministic full flow | P4 | todo |
| Benchmarks/evals | MUST | Measured methodology/results and limitations reported | P2/P3 | active; retrieval benchmark completed at 165fc04, deterministic investigation evaluation remains |
| Final release docs | MUST | Clean-clone instructions and final report with verified/unverified split | All | todo |
