# Roadmap

Status legend: `todo`, `active`, `done`, `blocked`, `unverified`.

## Phase 0 — Preflight (`active`)

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Repository and environment audit | MUST | Git, docs, tests, toolchains, ports, Docker and pgvector availability recorded | None | done |
| Living project docs | MUST | AGENTS, roadmap, progress, decisions, known issues, and architecture contract exist | Audit | done |
| Baseline and gap analysis | MUST | Actual commands/results and done/partial/missing assessment documented | Audit | done |

## Phase 1 — Walking skeleton

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Compose platform | MUST | API, worker, Postgres+pgvector, frontend start from a clean clone | P0 | active |
| Backend foundation | MUST | Migration, readiness, correlation logs, metrics, workspace auth, incident CRUD | Compose | active |
| Alert ingestion | MUST | Authenticated Alertmanager webhook is idempotent and creates/deduplicates incidents | Backend | active |
| Investigation loop | MUST | Persistent/recoverable job runs deterministic provider through real tools/evidence pipeline | Backend | active |
| Live UI | MUST | User can authenticate and follow an investigation via SSE | API | active |
| Phase gate | MUST | Unit/integration/end-to-end full flow green and documented | All P1 tasks | todo |

## Phase 2 — Integrations and knowledge

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Prometheus/Loki adapters | MUST | SSRF-safe URLs, timeouts/retries/error normalization/capability discovery covered by tests | P1 | todo |
| Knowledge ingestion | MUST | Markdown/text validation, chunking, provenance and embedding versioning persist | DB | todo |
| Hybrid retrieval | MUST | pgvector + FTS + RRF with reproducible Recall@K/MRR evaluation | Knowledge | todo |

## Phase 3 — Investigation depth

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Bounded tools and findings | MUST | All specified tools, schemas, timeouts, provenance, contradiction/unknown tracking | P2 | todo |
| LLM providers | MUST | OpenAI-compatible and Ollama modes; deterministic CI/demo mode | Tool loop | todo |
| Chat and Grafana | SHOULD | Streaming chat plus Grafana links/discovery | P3 core | todo |

## Phase 4 — Frontend and hardening

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Complete operations UI | MUST | Required pages, themes, responsive/accessibility and SSE replay/reconnect | P3 | todo |
| Security and limits | MUST | Isolation/security/rate/resource regression coverage | P3 | todo |
| Expanded roles and dashboard | SHOULD | Roles beyond owner/member and self-monitoring Grafana dashboard | P4 core | todo |

## Phase 5 — Demo, evaluation, documentation

| Task | Tier | Acceptance criteria | Dependencies | Status |
| --- | --- | --- | --- | --- |
| Reproducible demo | MUST | Instrumented services, seven documented scenarios, seeds/reset, deterministic full flow | P4 | todo |
| Benchmarks/evals | MUST | Measured methodology/results and limitations reported | P2/P3 | todo |
| Final release docs | MUST | Clean-clone instructions and final report with verified/unverified split | All | todo |
