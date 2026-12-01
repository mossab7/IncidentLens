# IncidentLens — Current Product State

**Snapshot:** 2026-12-01 18:25:06 UTC
**Primary integration branch:** `feat/phase2-planning`
**Snapshot commit:** `3487852371b167516b684f6133f50a70ed2f1ba8`
**Latest accepted product integration represented by that tree:** `e2561025287789aa9237af1334f121689dbce552` (the difference through the snapshot commit is documentation/state only for backend, frontend, and tests).
**Method:** read-only Git/source/evidence inspection; no tests or services were run for this report. This is a point-in-time snapshot, not a project freeze.

Status tags: **VERIFIED** means source or recorded command evidence supports the statement; **ASSESSED** means a reasoned assessment from inspected source; **UNKNOWN** means not established. Component labels are **real**, **partial**, **fixture/mock**, **placeholder**, or **planned**.

## 1. Executive summary

**ASSESSED — maturity:** IncidentLens is a working local-development observability and investigation application with real FastAPI/PostgreSQL/pgvector services, a persistent worker, provider adapters, hybrid retrieval, deterministic and configurable LLM decision providers, persisted chat, and a small operational frontend. It is not yet a complete operational product or production-ready release.

**VERIFIED — what works:** authenticated workspace-scoped incident APIs; Alertmanager deduplication and resolve/refire lifecycle; queued investigations executed by a separate worker; bounded registered tools; evidence-linked structured findings; persisted chat with SSE resume; workspace-scoped knowledge retrieval; safe-configured Grafana discovery; incident list/detail/create/resolve UI; and the backend investigation event stream. The latest recorded integrated full gate on code SHA `e2561025287789aa9237af1334f121689dbce552` is `timeout 1200 ./scripts/verify.sh`, exit 0, with 111 unit tests, 49 PostgreSQL integration tests, 3 real Compose Playwright E2E tests, frontend checks/build, Compose checks, and workflow validation. Evidence: `docs/engineering/evidence/IL-P4-UI-HISTORY-API/e2561025287789aa9237af1334f121689dbce552/POST_INTEGRATION_GATE.txt`.

**ASSESSED — what's missing:** the frontend does not yet present persisted investigation history/detail/evidence and a reliable live reconnect journey; there is no knowledge-management UI; theme and accessibility/product polish remain; request-body, webhook-size, investigation-admission, and shared API rate limits are not implemented in this snapshot; the reproducible seven-scenario demo/reset workflow is absent; release/clean-clone documentation is unfinished. The root README at this snapshot is only a title.

**VERIFIED — local deployment:** Compose configuration builds API, worker, PostgreSQL with pgvector, frontend and Playwright runner. The real Compose E2E stack passed at `e256102...` under the full gate. This demonstrates local startup and test journeys, not a fresh-clone deployment following a complete README.

**ASSESSED — primary workflow:** a user can create or ingest an incident, start an investigation, have the worker retrieve evidence through registered tools, persist a structured result and follow persisted events over SSE. The existing browser flow is real and runs through Compose. The current UI does not yet make the complete investigation history/evidence workflow convenient or resilient enough for the roadmap's finished operational UI.

Top completion blockers are the remaining Phase 4 UI, the remaining security limits, the end-to-end demo, and final deployment/release documentation. External real-model quality is not demonstrated; deterministic mode is the reproducible local path.

## 2. Requirements traceability

The repository has no separate `docs/requirements/` directory. The original product requirement source found in this snapshot is `docs/ROADMAP.md`, which contains MUST/SHOULD tiers and acceptance criteria. The established 16-item mandatory denominator in `docs/engineering/PRODUCT_STATUS.md` maps the roadmap's product work and excludes Phase 0 process/documentation tasks. A separate SHOULD row covers persisted chat/Grafana; expanded roles/dashboard is optional. The detailed matrix is [REQUIREMENTS_COVERAGE.md](REQUIREMENTS_COVERAGE.md).

**VERIFIED — discrepancy:** `PRODUCT_STATUS.md` still calls investigation-quality evaluation partial and says the isolation candidate was rejected. At this snapshot the task database records `IL-P5-INVESTIGATION-EVAL` completed with integration SHA `f453feee8237da08ec916a6990611876be52bf60`, and its accepted code/evidence is in the integration tree; `IL-P4-SEC-ISOLATION` is completed with independent test/review and post-integration gate at `91f70cd`. Source/evidence and task records therefore supersede those stale summary cells. No separate security audit is implied.

## 3. Direct answers

### (a) What can a user do today?

In the documented local development mode, a user can use the demo bearer identity to create, list, filter, open, and resolve incidents; start an investigation; follow investigation progress; chat about persisted evidence with citations; and discover allowed Grafana dashboards when configured. Operators can ingest Alertmanager alerts and knowledge through APIs. The browser E2E journey exercises incident creation/resolution, investigation/SSE, and chat against actual Compose services (`frontend/e2e/phase1.spec.ts`, `incidents.spec.ts`, `chat.spec.ts`). **VERIFIED** at the integrated full-gate SHA above.

### (b) What exists but is not complete or broadly proven?

The API supports a paginated incident investigation-history route, but the snapshot UI does not render this history or a full finding/evidence detail view. The configured OpenAI-compatible/Ollama paths are implemented with bounded HTTP behavior, but real external credentials/service behavior are not evidenced by this snapshot. Synthetic retrieval and finding evaluations are reproducible but do not establish production quality. Static bearer-token authentication supports a local demo and a production configuration boundary, but there is no user-facing identity/login flow and the frontend embeds the development token. **ASSESSED** from `frontend/src/main.tsx`, `backend/app/config.py`, provider code and evaluation limitations.

### (c) What is entirely missing?

In the mandatory roadmap scope: completed operations UI, knowledge/runbook management UI, bounded API/request/resource limits, instrumented seven-scenario demo/reset, and finished clean-clone deployment/release instructions. The README exists but contains only `# IncidentLens`. Optional expanded roles/self-monitoring dashboard are not implemented.

### (d) What blocks completion?

The mandatory UI and security-limit tasks are still active in the committed task state; demo and release docs depend on them. Production use also needs an operable production identity handoff/front-end authentication contract. Real external model evaluation is unknown and is not a demonstrated capability; whether credentials are required depends on the original roadmap's external-evaluation clause, which is not a standalone requirement document in this repository.

### (e) Top remaining tasks

1. Finish investigation history/detail/evidence UI and resilient SSE replay/reconnect, then complete knowledge UI, accessibility/theme and browser coverage.
2. Implement the remaining body/payload/admission/rate limits with real PostgreSQL concurrency and migration lifecycle tests.
3. Build the reproducible instrumented demo and scenarios/reset.
4. Finish deterministic evaluation documentation corrections and final release docs; verify deployment from a clean checkout.
5. Run the final integrated E2E and independent acceptance against the exact release SHA.

## 4. Completion metrics

Using the **16 mandatory product rows** R-01–R-16 in the fixed inventory (not effort estimates):

| Measure | Count | Percent |
|---|---:|---:|
| Fully implemented mandatory requirements | 12 / 16 | 75% |
| Fully verified mandatory requirements | 12 / 16 | 75% |
| Accepted/integrated mandatory requirements | 12 / 16 | 75% |
| Independently approved and integrated mandatory requirements | 12 / 16 | 75% |
| Partially implemented mandatory requirements | 2 / 16 | 12.5% |
| Not implemented mandatory requirements | 2 / 16 | 12.5% |

R-12 and R-13 are partial; R-14 demo and R-16 final release documentation are incomplete. R-15 is counted complete because both retrieval and deterministic finding evaluations are in source, task state, integration ancestry, and independent evidence; the product status markdown is stale on this item. The 12 complete items are R-01–R-11 and R-15. The two SHOULD requirements are tracked separately and do not enter the denominator.

**Workflow coverage:** 3 recorded real Compose Playwright tests passed in the last integrated gate, including the base investigation/SSE journey, incident operations, and chat/reconnect. This does not cover the unfinished history/detail/knowledge UI or the complete roadmap demo.

## 5. Implemented architecture

**VERIFIED — real system components:** React/Vite frontend; FastAPI asynchronous API; SQLAlchemy async persistence; PostgreSQL with pgvector and full-text search; separate polling worker; configured Prometheus/Loki/Grafana/embedding/decision/chat adapters; deterministic local providers and test fixtures. It is a modular monolith plus a separate worker, not a collection of independently scaled services. The accepted rationale is in `docs/DECISIONS.md` ADR-001–004.

```mermaid
flowchart LR
  User[Browser / React UI] -->|Bearer HTTP, SSE| API[FastAPI API]
  AM[Alertmanager] -->|Webhook token| API
  API --> Auth[Workspace token mapping]
  API --> DB[(PostgreSQL + pgvector + FTS)]
  Worker[Polling worker] --> DB
  Worker --> Inv[Investigation orchestrator]
  Inv --> Tools[Schema-validated tool registry]
  Tools --> Prom[Prometheus adapter]
  Tools --> Loki[Loki adapter]
  Tools --> KB[Workspace hybrid retrieval]
  KB --> DB
  Inv --> LLM[Deterministic / OpenAI-compatible / Ollama]
  Inv --> DB
  API --> Grafana[Configured Grafana discovery]
  API --> DB
  DB -->|persisted investigation events| API
```

**ASSESSED:** only the diagrammed provider paths configured by deployment are real integrations. Tests use deterministic transport/embedding fixtures where explicitly named. The model-facing provider does not directly access database, shell, filesystem, or arbitrary network; tool requests are validated and executed by application code (`backend/app/tools/registry.py`, `tools/schemas.py`).

## 6. Workflows

| Workflow | Entry and modules | State/persistence and dependencies | Failure behavior and snapshot status |
|---|---|---|---|
| Authentication/workspace | `workspace_for_request` in `backend/app/auth.py`; token map from `Settings` | Bearer credential maps to a workspace slug; workspace row is inserted if absent. No request-selected workspace. | Invalid/missing token is 401. Static, non-expiring credentials; frontend embeds demo token. Production config validates separate token maps. **Partial identity UX.** |
| Alert ingestion/dedup | `POST /api/v1/webhooks/alertmanager`; `services/incidents.py:apply_alert` | Webhook token selects tenant; alert fingerprint+status+time hash; advisory transaction lock; unique receipt; create/reuse/resolve incident. | Duplicate receipt is no-op; resolved event closes an open incident; refiring can reopen/create lifecycle. Real PostgreSQL HTTP tests exist. Payload/resource caps beyond Pydantic/route behavior remain incomplete. |
| Manual incident | `POST/GET /api/v1/incidents`; `frontend/src/main.tsx` | Workspace-filtered CRUD; `resolve` persists status. | Errors rendered in UI; list/detail/create/resolve and filters have real Playwright test. |
| Investigation | `POST /api/v1/incidents/{id}/investigations`; worker `process_one`; `run_investigation` | Queued row + event; worker claims with `FOR UPDATE SKIP LOCKED`, marks running, executes bounded tool rounds, saves evidence/finding/status and terminal event. | Caught execution exceptions become failed with a stable reason; process death after `running` has no visible lease/reclaim mechanism for investigations. Provider timeouts/failures become bounded evidence/failure. |
| Retrieval | tool `knowledge`; `knowledge/retrieval.py:hybrid_search` | Workspace-filtered vector and FTS rankings are fused via RRF; embedding model/version/dimensions and source provenance persist. | Provider error returns 503 at API; empty retrieval is possible and should yield uncertainty. Quality results are synthetic fixtures, not live quality proof. |
| Chat | `chat_api.py`, `chat_service.py`, worker | Idempotent client turn key and request hash; queued/delta/terminal events; worker lease claim with fencing token; citation validation against authorized evidence. | Cancellation/timeout persisted as failure; reconnect replays IDs after Last-Event-ID. Tests cover races, worker reclaim and citations. **Real path; limits bounded for chat.** |
| SSE | `GET /api/v1/investigations/{id}/events` | Reads persisted event rows ordered by ID and polls; accepts nonnegative `Last-Event-ID` / `after`. | Invalid cursor 400; workspace authorization on investigation. Browser reconnect behavior is tested at Phase 1 and server replay at `test_sse_http.py`. UI has base progress, but broader history/detail resilience remains in progress. |

### Alert-to-incident sequence

```mermaid
sequenceDiagram
  participant AM as Alertmanager
  participant API as FastAPI webhook
  participant DB as PostgreSQL
  AM->>API: POST alerts + webhook token
  API->>DB: resolve token-mapped workspace
  API->>DB: advisory lock + receipt lookup
  alt duplicate delivery
    DB-->>API: prior receipt
  else new delivery
    API->>DB: insert/update incident + receipt/event
  end
  API-->>AM: 202 accepted
```

### Investigation and replay sequence

```mermaid
sequenceDiagram
  participant UI as React UI
  participant API as FastAPI
  participant DB as PostgreSQL
  participant W as Worker
  participant P as Telemetry/knowledge providers
  UI->>API: POST start investigation (Bearer)
  API->>DB: queued investigation + event
  W->>DB: claim queued row, mark running
  W->>P: bounded schema-validated tool call(s)
  P-->>W: normalized result or bounded error
  W->>DB: evidence + progress event + finding + terminal state
  UI->>API: GET events (Last-Event-ID)
  API->>DB: authorized ordered replay query
  DB-->>UI: event stream + keepalives
```

## 7. Edge cases and failure handling

**ASSESSED:** the table distinguishes explicit tests from source-only behavior. This is not a security audit.

| Edge case | Expected | Actual implementation | Test evidence | Remaining risk |
|---|---|---|---|---|
| Duplicate alert | Idempotent receipt, no duplicate incident | Workspace/source-key receipt plus advisory lock | `test_alertmanager_lifecycle_deduplicates_resolves_and_refires`; `test_concurrent_duplicate_deliveries_create_one_incident` | **VERIFIED** by real DB lifecycle suite; cap validation remains. |
| Resolved/refired alert | Resolve open incident, later firing has lifecycle semantics | `apply_alert` resolves; receipt identity includes status/timestamps | Same lifecycle test | **VERIFIED** integration; edge combinations beyond fixture unknown. |
| Out-of-order/duplicate SSE events | Replay strictly after cursor once in ascending ID | DB query filters `id > cursor`, orders by ID; stream cursor advances per event | `test_http_sse_reconnect_replays_later_events_once_in_order` | Stream polls indefinitely; client UX reconnect states incomplete. |
| Concurrent duplicate workspace creation | One workspace row | unique slug + insert-on-conflict | `test_simultaneous_first_auth_creates_one_workspace` | **VERIFIED** integration. |
| Concurrent investigation admission | Respect per-workspace cap | No such cap in this snapshot | None for the intended limit | Rate/resource task remains. |
| Concurrent chat claims | One worker owns turn | `FOR UPDATE SKIP LOCKED`, claim generation/token fencing | `test_two_workers_claim_one_chat_turn_once`, fencing/reclaim tests | Chat worker robustness better than investigation worker. |
| DB failure | Stable failure/retry; no corrupted partial state | Worker catches SQLAlchemy errors in loop; transactions govern writes | PostgreSQL tests cover selected flows, not all failure injection | Investigation process crash can strand `running`; migration fail behavior only indirectly exercised. |
| Provider timeout/error | Bounded normalized error, no secret/body leak | Safe HTTP provider with timeout/retry/response limits | `test_real_read_timeout_is_enforced`, provider timeout and response cap tests | Real external provider reliability is **UNKNOWN**. |
| Malformed Alertmanager payload | Reject safely before partial writes | Payload typed as generic dictionary then per-alert normalization; selected malformed tests exist | `test_alertmanager_rejects_malformed_alerts` | Explicit byte/alert count caps absent. |
| Empty retrieval | Explicit insufficiency, no invented causal claim | Empty tool results and finding contract support uncertainty | `test_unavailable_provider_is_unknown_not_confirmed`; finding evaluation cases | External LLM grounding beyond deterministic eval not proven. |
| Invalid LLM output/tool | Reject malformed/unregistered tool and finding | Pydantic schemas, registered tool map, finding evidence validation | `test_malformed_or_unknown_tools_are_rejected`, malformed finding boundary tests | Live provider corpus absent. |
| Prompt injection | Untrusted retrieved/log text must not alter tool policy | Tool arguments omit workspace/provider control; deterministic hostile pair evaluation | `test_untrusted_log_content_does_not_change_decision_or_tool_requests`; hostile-text finding eval | This is regression coverage, not a general proof against prompt injection. |
| Unauthorized tool use | Only registry tools with strict args and server-owned context | Tool orchestrator validates requests, supplies workspace context | Tool schema and decision-provider tests | Do not infer arbitrary model output safety beyond registered boundary. |
| Cross-workspace object/citation leak | Conceal with 404/no foreign data | Workspace filters, composite FKs, scoped evidence/citation lookup | `test_foreign_workspace_ids_are_hidden_across_http_resources`, SSE isolation, chat citation tests | Source inspection is not audit. |
| Expired token | Reject expired identity | Static bearer maps have no expiry semantics | No expiration test | Token rotation/revocation mechanism not in app. |
| SSE malformed cursor | Reject 400 | Noninteger/negative Last-Event-ID rejected | `test_http_sse_reconnect_replays_later_events_once_in_order` covers replay; cursor negative case in focused API tests | No retention/compaction protocol specified. |
| Worker restart during chat | Reclaim expired turn without duplicate terminal events | Lease timestamps, generation fencing | `test_worker_restart_reclaims_expired_running_turn_without_duplicate_terminal_events` | **VERIFIED** integration. |
| Worker restart during investigation | Recover running investigation | No persisted lease recovery for investigation status | No recovery test found | A hard process crash may leave the row `running` indefinitely. |
| Resource exhaustion/rate abuse | Bound body, queues and routes | Provider and chat bounds exist; general HTTP/body/rate/investigation queue cap absent | No tests for missing caps | Mandatory security limits task is active. |
| Migration failure | Do not serve before schema ready | Compose API command chains `alembic upgrade head && uvicorn` | `test_alembic_upgrade_downgrade_and_reupgrade_real_pgvector` | Failure path not separately fault-injected in reviewed evidence. |
| Secret exposure | Never leak secrets in logs/errors/frontend | `SecretStr`, safe provider errors; frontend contains development token | auth secret-safety tests and provider error tests | Production frontend identity/configuration contract is unfinished. |

## 8. Data model

**VERIFIED from `backend/app/models.py` and migrations:** tables are `workspaces`, `incidents`, `alert_receipts`, `investigations`, `investigation_evidence`, `investigation_events`, `chat_turns`, `chat_events`, `incident_events`, `knowledge_sources`, and `knowledge_chunks`. UUID keys identify tenant-owned entities; event streams use ordered integer IDs. Composite foreign keys bind incident, investigation, evidence, chat, and knowledge relations to the same workspace where modeled. `alert_receipts` is unique by `(workspace_id, source_key)`; chat turns are idempotent by `(workspace_id, investigation_id, client_turn_id)`.

```mermaid
erDiagram
  WORKSPACES ||--o{ INCIDENTS : owns
  INCIDENTS ||--o{ ALERT_RECEIPTS : receives
  INCIDENTS ||--o{ INVESTIGATIONS : investigates
  INCIDENTS ||--o{ INCIDENT_EVENTS : records
  INVESTIGATIONS ||--o{ INVESTIGATION_EVIDENCE : produces
  INVESTIGATIONS ||--o{ INVESTIGATION_EVENTS : emits
  INVESTIGATIONS ||--o{ CHAT_TURNS : discusses
  CHAT_TURNS ||--o{ CHAT_EVENTS : streams
  WORKSPACES ||--o{ KNOWLEDGE_SOURCES : owns
  KNOWLEDGE_SOURCES ||--o{ KNOWLEDGE_CHUNKS : chunks
```

**VERIFIED:** `0001_initial.py` creates pgvector extension; `0003_knowledge.py` defines 768-dimensional vector storage, HNSW cosine index and FTS trigger/index; `0007_incident_workspace_integrity.py` adds composite tenant relationships. Migration lifecycle test `test_alembic_upgrade_downgrade_and_reupgrade_real_pgvector` exercises a disposable PostgreSQL/pgvector DB. Alembic has seven committed migrations at this SHA.

**ASSESSED — consistency considerations:** investigation events carry the investigation FK but not a `workspace_id`; their HTTP query joins the parent investigation and filters workspace. This makes the app query the isolation boundary for that event table. Worker updates investigation result/events in its DB session; a crash after committing `running` and before terminal persistence has no lease/reclaim path in `worker.py`, unlike chat turns. Alert receipt and incident writes rely on the request transaction plus database uniqueness/advisory locks.

## 9. API and frontend inventory

All `/api/v1` user routes use the bearer-token workspace dependency unless noted. “Coverage” below is the recorded test family in this snapshot, not a claim that every parameter/failure path is covered.

| Method / route | Purpose / auth | Snapshot coverage / status |
|---|---|---|
| `GET /healthz` | Liveness; no auth | Source-only simple response. |
| `GET /readyz` | DB readiness; no auth | Source executes `SELECT 1`; integration stack uses it. |
| `GET /metrics` | Prometheus metrics; no auth | Source renders counters/histogram; access boundary not established. |
| `POST /api/v1/incidents` | Create workspace incident; bearer | API lifecycle and `incidents.spec.ts`; real Compose. |
| `GET /api/v1/incidents` | List current workspace; bearer | API/UI test coverage. |
| `GET /api/v1/incidents/{id}` | Incident detail; bearer | Cross-tenant 404 and UI detail coverage. |
| `POST /api/v1/incidents/{id}/resolve` | Resolve incident; bearer | Lifecycle and browser tests. |
| `POST /api/v1/incidents/{id}/investigations` | Queue investigation; bearer | Worker, API lifecycle, Phase 1 browser tests. |
| `GET /api/v1/incidents/{id}/investigations` | Paginated summary history; bearer | Real PG HTTP pagination/ties/cursor/auth/isolation tests; no history UI yet. |
| `GET /api/v1/investigations/{id}` | Investigation summary/finding; bearer | Worker/API/security tests. |
| `GET /api/v1/investigations/{id}/events` | Persisted SSE progress/replay; bearer | Real HTTP replay/order/workspace tests and Playwright base journey. |
| `POST /api/v1/webhooks/alertmanager` | Token-mapped alert ingestion; separate webhook token | Lifecycle/dedup/malformed/tenant tests. |
| `POST /api/v1/knowledge/sources` | Ingest workspace Markdown/text; bearer | Real DB ingestion tests; **no UI**. |
| `GET /api/v1/knowledge/search` | Hybrid search; bearer | Real DB retrieval/isolation tests and evaluation. |
| `GET /api/v1/incidents/{id}/grafana/dashboards` | Configured safe dashboard search; bearer | Provider tests and isolated Grafana/browser fixtures; **optional requirement already integrated**. |
| `POST /api/v1/investigations/{id}/chat/turns` | Queue idempotent chat turn; bearer | Real HTTP PostgreSQL tests and `chat.spec.ts`. |
| `GET /api/v1/investigations/{id}/chat/turns/{turn_id}/events` | Stream/replay chat events; bearer | Disconnect/reconnect/worker/citation tests. |
| `GET /api/v1/investigations/{id}/chat/evidence/{evidence_id}` | Authorized citation detail; bearer | Citation-isolation tests. |

**Frontend page:** `frontend/src/main.tsx` is a single screen/component, not a routed multi-page application. It has incident list search/status/severity filters, create, open detail, resolve, start investigation, progress SSE, chat/citations, and Grafana discovery. **Partial.** API calls use one shared `api()` helper and the fixed development bearer token. `styles.css` contains responsive breakpoints/focus styles. The snapshot has no history pagination/detail findings page, no knowledge management page, no persisted theme switch, and no true login/workspace selection. Loading/error states exist for current interactions; a disconnected SSE state/replay UX is limited. Browser tests are real Compose tests, not mocked responses.

## 10. Testing and CI

**VERIFIED recorded gates:** `.github/workflows/verify.yml` installs uv, Node 22/pnpm and Docker Buildx, then runs `./scripts/verify.sh`. The script covers Ruff format/check, strict mypy, unit tests, PostgreSQL integrations, frontend install/lint/typecheck/build, Compose config/build, Playwright Compose E2E, and agent setup validation.

| Evidence SHA | Command | Result recorded |
|---|---|---|
| `e2561025287789aa9237af1334f121689dbce552` | `timeout 1200 ./scripts/verify.sh` with isolated networks | Exit 0; 111 unit, 49 PG integration, 3 Playwright E2E plus static/frontend/Compose/workflow checks (`POST_INTEGRATION_GATE.txt`). |
| `d7a4b4b66cc200db4b0ca86e8f2889bfd69a2de7` | Independent exact-SHA full gate and focused HTTP suite | Exit 0; 111 unit, 49 PG integrations, 3 E2E; history HTTP 4/4. `tester/RESULT.txt`; independent reviewer APPROVED. |
| `91f70cdedad0c3934a8e74024dc561ae80a1291c` | `timeout 1200 ./scripts/verify.sh` | Exit 0; 111 unit, 40 PG, 2 E2E; isolation candidate independently tested/reviewed. |
| `f453feee8237da08ec916a6990611876be52bf60` / candidate `9b0cc9...` | Full gate + `evaluate_findings.py --offline --strict` | Full gate exit 0 on verified checkpoint `322cb37...`; strict deterministic evaluator passed 10/10 cases, all metrics 1.0, zero unsupported claims; independent review APPROVED. |

**Real services vs fixtures:** PostgreSQL/pgvector integration and Compose browser journeys are real local services. Deterministic decision/chat modes are real application code through production tool/evidence paths. Retrieval/findings corpora and test provider transports are synthetic fixtures. Real external model or production monitoring-service validation is not established here.

**Known test limitations:** some tests intentionally print an asyncio “Task was destroyed but pending” warning even while pytest exits 0; it is recorded in gates. This report did not execute any test. “Never-run” means not assessed across all historical tests; no claim is made that every repository test was run at this snapshot. The latest integrated gate is the evidence basis.

## 11. Security

This section is source/evidence inspection, **not a security audit**.

- **Implemented:** production/dev auth modes; production startup rejects weak/missing/overlapping maps and development auth in production; `SecretStr` settings; separate user/webhook token maps; workspace derived from token; cross-workspace API 404 behavior; composite DB constraints; SSRF-aware URL validation, per-request DNS revalidation and pinned IP transport, redirect denial, time/response limits; strict registered tools and argument schemas; evidence-backed finding/citation validation; chat content limits/active-turn limits; prompt-injection regression cases. Evidence includes `tests/test_auth_security.py`, `tests/integration/test_auth_security.py`, `test_workspace_isolation.py`, `test_providers.py`, `test_decision_provider.py`, `test_tools.py`, `test_chat.py` and real HTTP integration tests.
- **Missing/incomplete:** 1 MiB global request-body cap, Alertmanager count/label byte caps, investigation concurrency cap, shared global/workspace rate limits are absent at snapshot and are mandatory follow-up scope. There is no user-facing login/session/expiry/rotation flow. Frontend hardcodes `dev-owner-token`; production API configuration rejects this dev map, so production UI needs an identity/configuration integration before production use. `/metrics` and health endpoints are unauthenticated in source; deployment/network trust boundary is not fully documented for them.
- **Unknown:** external gateway/identity-provider behavior, production secret-store setup, TLS termination, log retention/redaction in a deployed environment, dependency vulnerability state, and independent penetration assessment.

## 12. Deployment and operations

**VERIFIED local-dev:** `compose.yaml` defines Postgres pgvector, API, worker, frontend and `e2e` profile. API command runs `alembic upgrade head` before Uvicorn. Compose health-checks Postgres; `/readyz` queries DB; worker polls the database and sleeps when idle. The integrated full gate built Compose services and ran actual Playwright against them with exit 0 at `e256102...`.

**ASSESSED production readiness:** not ready. The stack has development defaults, static tokens, no production login UI, incomplete rate/resource caps, no documented clean-clone install/run guide (README contains only title), and no tested production secret manager or TLS gateway. No actual fresh-clone walk-through was recorded. Operator commands/environment configuration are scattered across `docs/SECURITY.md`, `docs/GRAFANA.md`, Compose, and engineering docs. Logging/correlation IDs and basic Prometheus metrics exist; full operational dashboards/alerting are optional/incomplete.

## 13. Architectural decisions

| Decision | Documented rationale | Inferred trade-off / alternatives | Reconsider when |
|---|---|---|---|
| Modular monolith + separate worker | ADR-001: small deployment, explicit durable background work | Fewer services and shared schema simplify local operation; polling/worker failure domains and scaling are coarse. Alternative: external queue/task broker. | Throughput, queue latency, or independent scaling requires a broker/service split. |
| Async FastAPI/SQLAlchemy/PostgreSQL | Described by architecture and code | One DB is durable source of incident/investigation/chat/event state; transaction correctness important. Alternative: document/event store. | Query load/storage growth or event-retention requirements change. |
| Deterministic mode uses same tool loop | ADR-002: demo/CI without canned finding | Reproducible local behavior; not evidence of external model quality. Alternative: mocked provider only, rejected for main flow. | Deterministic behavior diverges from live provider contracts. |
| Hybrid retrieval (pgvector + FTS + RRF) | ADR-003/004: combined semantic/lexical ranking with workspace/provenance | Uses one DB and straightforward fusion; synthetic benchmark is small; no production quality guarantee. Alternatives: external vector engine, reranker. | Larger corpus or judged production relevance justifies complexity. |
| Static bearer tokens map workspace | `docs/SECURITY.md`: explicit credentials, production fail-closed | Small service boundary; no users, roles, sessions, expiry or rotation service. Alternative: OIDC gateway/session service. | Before production UI use or multi-user admin experience. |
| Persisted DB events + SSE replay | Architecture: replayable streams; code queries event rows | Supports reconnect without Redis; polling every second and unbounded event retention may constrain scale. Alternative: broker/WebSocket. | Event volume/latency/retention needs grow. |
| Workspace filtering plus composite FKs | Source queries and `0007` migration; tested isolation | Defense-in-depth at query/schema boundaries; investigation events rely on parent join rather than workspace FK. Alternative: row-level security. | More tenants or uncontrolled query code makes DB RLS valuable. |
| Provider adapters with DNS-pinned safe HTTP | `docs/ARCHITECTURE.md` explicitly documents SSRF boundary | Adds transport complexity but protects server-side requests; private deployment requires CIDR config. Alternative: outbound proxy/service mesh. | Provider topology changes or shared egress proxy becomes standard. |
| Tool registry mediates LLM actions | Architecture contract and code | Model can request only bounded schema tools; no direct shell/DB/network. Alternative: unrestricted agent execution is explicitly disallowed. | New tools need separate authorization, budget and audit review. |
| Transaction/uniqueness/advisory lock for alert dedup | `apply_alert` comment documents lock and DB uniqueness backstop | Serializes same alert identity and makes duplicates safe; hash collisions/lock contention are theoretical considerations. Alternative: pure unique constraint/upsert. | High contention or changed delivery identity needs measured redesign. |
| Chat worker lease/fencing | Architecture and `chat_service.py`; tests document race constraints | Disconnect does not cancel/repeat provider generation; more state and lease recovery logic. Alternative: request-bound stream generation. | Lease tuning or persistent job system changes. |
| Demo/release topology | Compose is current topology | Local reproducibility is strong; deployment still one stack and not fresh-clone documented. Alternative: Kubernetes/microservices are not currently justified. | Release operational requirements establish need. |

## 14. Current engineering activity (informational only)

This activity is not changed by the report. The snapshot task state (`docs/engineering/state/tasks.json` at `3487852`) records `IL-P4-UI-INVESTIGATIONS` and `IL-P4-SEC-LIMITS` as implementing; report-time parent messages showed their implementer agents active in isolated worktrees. Their branch refs at the snapshot were still based on accepted product `e256102...`; the UI worktree had uncommitted frontend edits. No candidate SHA or independent approval existed for these active tasks at snapshot. The reporting task does not inspect or alter their worktrees.

| Item | Label | SHA/state observed |
|---|---|---|
| `feat/phase2-planning` | integrated | `3487852371b167516b684f6133f50a70ed2f1ba8` snapshot |
| `feat/p4-ui-history-api` | integrated | candidate `d7a4b4b...`; merged at `e256102...`; tester PASS/reviewer APPROVED |
| `feat/p4-ui-incidents` | integrated | `703d2cff...`; merged at `6cf5730...`; tester/reviewer and post-gate evidence |
| `feat/p4-security-isolation-repair1` | integrated | `5c6d92f...`; merged at `91f70cd...`; old rejected `b4a5c07...` remains unmerged |
| `feat/p4-security-auth-attempt2-clean` | integrated | `c3ab51f...`; merged at `72667d1...` |
| `feat/p4-ui-investigations` | in-progress | branch ref at `e256102...`; uncommitted isolated UI edit observed; no candidate SHA |
| `feat/p4-security-limits` | in-progress | branch ref at `e256102...`; implementer active; no candidate SHA |
| `quarantine/f481396` | quarantined | `f481396db5e791dd82dfa074a6481cd9896e307c`; preserved |
| `feat/phase-1-verification` | rejected candidate history | `b2d14dc...`/earlier Phase 1 candidates preserved; not the accepted product integration |
| `feat/p5-finding-eval-final-clean` | integrated history | `9b0cc9...` evaluation candidate is ancestor; later accepted integration/checkpoint includes `f453feee...` |

Rejected candidates are preserved and unmerged: security isolation `b4a5c078...`; chat cancellation attempts `cd381f0...`, `0565747...`, `76732da...`, `52ccc92...`; investigation evaluation `f3e6e43...` and `546b794...`. Historical orchestration branches remain outside product scope; they are not release blockers under the current mission.

## 15. Remaining roadmap

The original `docs/ROADMAP.md` remains authoritative; this list is a status summary only.

| Group | Remaining work | Dependency / priority |
|---|---|---|
| Critical functionality | Investigation history/detail/evidence/provenance UI and live reconnect; knowledge/runbook management UI; operational UI acceptance | Active `IL-P4-UI-INVESTIGATIONS`, then remaining `IL-P4-UI` child tasks. |
| Security/reliability | 1 MiB pre-parse body cap; Alertmanager payload/label caps; queued/running investigation cap; shared per-workspace/route PostgreSQL rate limits; Retry-After; migration/concurrency tests | Active `IL-P4-SEC-LIMITS`; then parent security full gate. |
| Testing | Complete UI browser regressions for history/detail/SSE reconnect, accessibility; final integrated full gate and fresh-clone path | After UI/security integration; independent exact-SHA tester and reviewer required. |
| UX | Theme persistence, complete loading/empty/error/disconnected states, keyboard/mobile/accessibility polish, no dead controls | UI children, before demo. |
| Performance | No production latency/scale target measured; add only as required by original roadmap after mandatory behavior | Optional/unknown; synthetic benchmark is not production performance evidence. |
| Deployment | Reproducible documented clean clone, config/migration/provider setup, production identity/TLS/secret-store boundary | After mandatory product and security work. |
| Evaluation | Retrieval evaluation complete; deterministic investigation evaluation complete; preserve synthetic limitations and avoid claims of live model quality | No mandatory evaluation task left in task state, but reconcile stale PRODUCT_STATUS. |
| Demo/docs | Seven-scenario instrumented demo with seed/reset; root README, install/config/run/troubleshooting/known limitations and final verified/unverified report | `IL-P5-DEMO` after UI/security; `IL-P5-RELEASE-DOCS` after demo/evals. |
| Optional | Expanded roles/self-monitoring dashboard | `IL-P4-ROLES-DASHBOARD` SHOULD; not a mandatory release blocker. |
