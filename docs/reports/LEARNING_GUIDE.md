# IncidentLens — Learning Guide

**Snapshot:** 2026-12-01 18:25:06 UTC
**Primary branch / commit:** `feat/phase2-planning` / `3487852371b167516b684f6133f50a70ed2f1ba8`
**Accepted product integration represented:** `e2561025287789aa9237af1334f121689dbce552`
This guide describes the implementation at that snapshot. No tests were run to prepare it. For the product state and evidence limits, see [PROJECT_STATE_REPORT.md](PROJECT_STATE_REPORT.md).

## 1. Modular monolith and separate worker

**What it is:** One API application and domain codebase, plus a separate worker process that shares PostgreSQL.
**Why IncidentLens uses it:** incident intake and investigation lifecycle need persistent state without creating many deployable services. ADR-001 documents the goal of keeping deployment small and background work explicit.
**Where:** `backend/app/main.py`, `backend/app/worker.py`, `backend/app/db.py`, `compose.yaml`.
**How it works here:** the API creates an investigation row and `queued` event. The worker polls and claims one queued row with `FOR UPDATE SKIP LOCKED`, marks it running, runs the investigation and persists the result.
**Trade-offs:** PostgreSQL is both application store and queue; this keeps local setup simple, but polling and shared DB load limit independent scaling. Investigation rows lack the chat worker's lease/reclaim mechanism, so a hard worker crash can strand a running investigation.
**Edge cases:** simultaneous workers, worker restart, DB unavailable, exception after claim, and transaction boundaries. Chat has dedicated claim fencing/recovery tests; investigation hard-crash recovery is not demonstrated.
**How tested:** `tests/integration/test_worker.py`, `test_chat_http.py` worker concurrency/reclaim cases, migration/integration fixtures, actual Compose E2E. Latest full integrated gate record is exit 0 at SHA `e256102...`.
**Interview-ready:** explain why the work request must be committed before background execution, how row locking prevents two workers claiming the same queued item, and how a lease would make investigation recovery robust.

## 2. Workspace identity and tenant isolation

**What it is:** The workspace is the security scope applied to every incident and related data access.
**Why:** alerts and investigation evidence from one tenant must not be reachable by another. The architecture and original roadmap make workspace separation mandatory.
**Where:** `backend/app/auth.py:workspace_for_request`, `backend/app/config.py:Settings`, `backend/app/services/incidents.py:get_incident`, API queries in `main.py`, `backend/app/models.py`, migration `0007_incident_workspace_integrity.py`.
**How:** bearer token maps server-side to workspace slug; user input cannot choose workspace. API filters records by that workspace. Composite unique/FK constraints prevent cross-workspace references for incident-linked records. Unknown foreign objects generally return 404.
**Trade-offs:** static tokens simplify local use but do not provide human identity, expiry, delegated roles, or self-service rotation. Query predicates remain important for tables not protected by composite FKs (for example investigation events join through the parent).
**Edge cases:** missing/invalid token, simultaneous first workspace creation, foreign incident IDs, webhook payload workspace spoofing, citations and SSE leaks.
**How tested:** `test_auth_security.py`, `test_workspace_isolation.py`, `test_sse_http.py`, `test_chat_http.py` citation cases; isolation candidate `5c6d92...` passed independent PostgreSQL tests and integrated full gate at `91f70cd...`, exit 0.
**Interview-ready:** explain why the server derives tenant identity from credentials, why every query still carries a tenant predicate, and how composite foreign keys provide a second defense.

## 3. Idempotent alert ingestion and transactions

**What it is:** Repeated delivery of one Alertmanager lifecycle event creates one durable effect.
**Why:** webhook senders retry on timeouts and networks can duplicate events.
**Where:** `backend/app/main.py:alertmanager_webhook`, `backend/app/services/incidents.py:normalize_alert` and `apply_alert`, models `AlertReceipt`, `Incident`, `IncidentEvent`.
**How:** normalize labels/fingerprint/status/timestamps; hash the delivery identity; take transaction advisory lock keyed by workspace and alert; look for a receipt; then create/reuse/resolve the incident and store receipt in the request transaction. Unique `(workspace_id, source_key)` is the durable duplicate backstop.
**Trade-offs:** lock serializes same-key processing and PostgreSQL-specific primitives increase database coupling. Alert payload limits remain unfinished.
**Edge cases:** duplicate receipt, resolved event for unknown alert, refire, same fingerprint with changed state, concurrent deliveries and DB transaction rollback.
**How tested:** `test_alertmanager_lifecycle_deduplicates_resolves_and_refires`, `test_concurrent_duplicate_deliveries_create_one_incident`, malformed and tenant mapping tests against real PostgreSQL.
**Interview-ready:** distinguish delivery identity from alert fingerprint, and explain why the advisory lock and unique receipt constraint complement each other.

## 4. Investigation orchestration and structured findings

**What it is:** A bounded loop lets a decision provider request approved telemetry/knowledge tools and builds an evidence-backed finding.
**Why:** IncidentLens needs investigation beyond static alert text while ensuring conclusions cite real collected evidence.
**Where:** `backend/app/investigation.py`, `backend/app/tools/registry.py`, `tools/schemas.py`, `tools/finding.py`, `providers/decision.py`, `docs/ARCHITECTURE.md`.
**How:** provider returns a structured decision; tool requests are checked against strict registered schemas; application fills workspace/database context and executes a bounded set of calls; results are persisted as evidence; finding schema references evidence and records hypotheses, unknowns and advisory recommendations.
**Trade-offs:** strict schemas and bounded rounds reduce agent flexibility but keep the capability surface narrow. Deterministic provider is reproducible, but its output is not a measurement of external model quality.
**Edge cases:** malformed provider output, unregistered tool, timeout, unavailable telemetry, empty/contradictory evidence, hostile retrieved text, claims without citations.
**How tested:** `tests/test_investigation.py`, `test_tools.py`, `test_decision_provider.py`, `test_finding_evaluation.py`; deterministic finding evaluation passed strict offline mode with 10/10 synthetic cases and zero unsupported claims at integrated evaluation checkpoint `f453feee...` (recorded command exit 0).
**Interview-ready:** explain why the LLM proposes actions but does not execute arbitrary code, how evidence IDs bind claims to tool output, and why “insufficient evidence” is a valid outcome.

## 5. SSRF-safe provider HTTP

**What it is:** A server-side HTTP client validates destinations and bounds the request/response.
**Why:** alert data must not choose internal URLs, and provider integrations must not become a path to arbitrary network access.
**Where:** `backend/app/providers/http.py:validate_base_url`, `_PinnedBackend`, `_PinnedTransport`, `SafeHttpProvider`; provider subclasses in Prometheus/Loki/Grafana/decision/embedding modules.
**How:** base URLs are deployment-owned; reject credentials/query/fragments/path traversal; resolve DNS before each request and reject disallowed IPs; pin the validated IP at socket connection while preserving hostname/SNI; disable redirects; bound timeout, retry, response bytes and result counts. Private addresses require explicit CIDR configuration.
**Trade-offs:** low-level httpcore transport code is complex; DNS pinning and strict CIDRs reduce flexibility and require correct deployment config.
**Edge cases:** DNS rebinding, mixed public/private answers, redirect to internal host, encoded traversal, oversized response, timeout, TLS verification.
**How tested:** `tests/test_providers.py` includes DNS rebinding/pinned IP/redirect/timeout/size tests; `tests/test_grafana.py` covers allowlists and configured URLs.
**Interview-ready:** explain the TOCTOU flaw in “resolve then ordinary HTTP request,” and how pinning the socket destination addresses it while retaining Host/SNI.

## 6. PostgreSQL hybrid retrieval

**What it is:** Two workspace-scoped rankings, vector similarity and lexical full-text, are combined by reciprocal-rank fusion (RRF).
**Why:** semantic matching helps paraphrases while lexical matching preserves exact terms; one ranking can complement the other.
**Where:** `backend/app/knowledge/ingestion.py`, `knowledge/embeddings.py`, `knowledge/retrieval.py:hybrid_search`, migration `0003_knowledge.py`, `docs/evaluation/retrieval-methodology.md`.
**How:** validate and deterministically chunk Markdown; persist source metadata, content hash, vector and embedding model/version/dimension; PostgreSQL stores a vector and `tsvector`; retrieval filters each ranking by workspace then fuses ranks.
**Trade-offs:** using PostgreSQL avoids another service; HNSW/English FTS are practical but language/corpus scale and tuning matter. The small synthetic benchmark measured lexical Recall@5 0.1, vector 0.9, hybrid 0.9; hybrid did not beat vector.
**Edge cases:** empty query, empty results, mismatched embedding dimensions/versions, concurrent source replacement, workspace leakage, stale source replacement.
**How tested:** `tests/integration/test_knowledge.py`, `test_retrieval_evaluation.py`, `test_evaluation_metrics.py`; real PostgreSQL/pgvector evaluation evidence at `165fc04...`.
**Interview-ready:** explain why RRF uses ranks rather than incomparable raw scores, why workspace filtering must occur before fusion, and why synthetic Recall@K is not production quality evidence.

## 7. Persisted SSE events and replay

**What it is:** Server-Sent Events stream persisted records with monotonically increasing IDs; clients reconnect from the last event ID.
**Why:** browsers can reconnect after network loss without losing already committed progress.
**Where:** `main.py:investigation_events`; `chat_api.py:turn_events`; `InvestigationEvent` and `ChatEvent` models; frontend stream parsers in `main.tsx`.
**How:** authorized stream validates the parent object, parses nonnegative cursor, selects later rows in ID order, emits id/event/data frames and a keepalive, then polls again. Chat has its own persisted global event IDs and resumes after Last-Event-ID.
**Trade-offs:** persisted replay avoids broker state, but polling consumes DB work and events have no shown retention policy. Browser parser/retry/error states need further UX work.
**Edge cases:** disconnect between event and cursor storage, malformed IDs, duplicate delivery, slow consumers, event storage growth, workspace scoping.
**How tested:** `tests/integration/test_sse_http.py::test_http_sse_reconnect_replays_later_events_once_in_order` and workspace isolation; chat reconnect tests and actual Compose Playwright.
**Interview-ready:** explain at-least-once delivery expectations, cursor advancement, idempotent client rendering, and why persistence enables replay.

## 8. Durable chat turns and worker fencing

**What it is:** Chat prompts become persisted queued jobs; a worker produces ordered deltas and terminal status independently of the HTTP connection.
**Why:** browser disconnect should not duplicate or cancel model generation; clients can reconnect.
**Where:** `backend/app/chat_service.py:queue_turn`, `process_chat_one`, `_finalize_chat_turn`, `_finalize_cancelled_chat_turn`; `chat_api.py`; `ChatTurn` and `ChatEvent`.
**How:** unique client turn key plus body hash provides idempotency; worker claims with row lock and stores claim generation/token; terminal write is fenced against stale workers; events are replayable; citation text is validated against evidence for the same investigation/workspace.
**Trade-offs:** strong race handling adds lease/fencing state and more tests; no external task broker is needed.
**Edge cases:** duplicate client retry with same/different body, simultaneous worker claim, cancellation during setup/commit, expired lease, invalid citation, truncated provider stream.
**How tested:** extensive `tests/integration/test_chat_http.py` including `test_worker_restart_reclaims_expired_running_turn_without_duplicate_terminal_events`, fencing, cancellation and replay cases; chat cancellation fix integrated at `454fee...`.
**Interview-ready:** explain why an idempotency key alone is insufficient after a worker lease expires, and how generation fencing prevents stale finalization.

## 9. Evidence, deterministic evaluation, and test evidence

**What it is:** Evidence rows persist tool, provenance, captured time and content; the finding evaluator compares generated structures to labeled synthetic cases.
**Why:** conclusions should be traceable and unsupported assertions measurable.
**Where:** `models.py:Evidence`; `tools/finding.py`; `evaluation/findings.py`; `scripts/evaluate_findings.py`; `docs/evaluation/FINDINGS_EVAL.md`.
**How:** the evaluator loads a versioned corpus, passes in-memory ORM evidence to the deterministic provider, checks schema, evidence identity/content, fact references, abstention and recommendations, then writes machine-readable results.
**Trade-offs:** deterministic labels make regressions reproducible but only test contract grounding on curated cases.
**Edge cases:** fabricated evidence under a valid ID, missing/foreign evidence IDs, unsupported causal hypotheses, unsupported unknowns/actions, hostile text.
**How tested:** strict CLI and unit tests; independent result reports exit 0 on integrated evaluation checkpoint `f453feee...`, synthetic corpus 10/10 with zero unsupported claims.
**Interview-ready:** explain what the evaluator can and cannot conclude, and why a perfect synthetic score says nothing about live causal accuracy.

## 10. Deployment topology and operations

**What it is:** Docker Compose runs PostgreSQL/pgvector, API, worker, frontend and optional browser E2E runner.
**Why:** one reproducible local stack supports implementation and end-to-end validation.
**Where:** `compose.yaml`, Dockerfiles, `scripts/verify.sh`, `.github/workflows/verify.yml`.
**How:** Postgres health check gates dependencies; API runs Alembic upgrade before Uvicorn; API has readiness and Prometheus metrics; worker polls durable work.
**Trade-offs:** convenient local startup; production deployment, credentials, identity, rate limits, clean-clone docs and recovery operations remain incomplete.
**Edge cases:** default ports/networks occupied, Docker address pool exhausted, DB unavailable, migration failure. Recorded verification recovered network pool issues with task-scoped overrides; no global daemon changes.
**How tested:** real Compose E2E and builds in `timeout 1200 ./scripts/verify.sh`, exit 0 at `e256102...`.
**Interview-ready:** explain why local Compose readiness is not production readiness and what a clean-clone runbook must prove.
