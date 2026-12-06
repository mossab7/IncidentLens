# Phase 0 gap analysis

Audited on 2026-11-29 against the IncidentLens mission. The repository contained only an
initial `README.md` commit; its file is currently deleted in the inherited working tree
and has deliberately not been restored or staged by this work.

| Area | Status | Evidence / gap |
| --- | --- | --- |
| Repository governance | partial | Git repository and remote exist; contributor rules, roadmap, decisions and progress docs were added during Phase 0. No CI configuration exists yet. |
| Backend/API | missing | No Python manifest, application, migrations, models, API, auth, metrics, logging, or worker existed. |
| Database | partial | Dockerized PostgreSQL 16 + pgvector was verified with `CREATE EXTENSION vector`; no schema or migration exists. |
| Alert ingestion/lifecycle | missing | No webhook, idempotency mechanism, incident model, or lifecycle implementation exists. |
| Providers | missing | No fake, Prometheus, Loki, Grafana, or LLM provider code exists. |
| Investigation | partial | The stable v1 finding contract and bounded-tool architecture are documented; no orchestration or evidence persistence implementation exists. |
| Knowledge/retrieval | partial | Hybrid retrieval decision is documented; no ingestion, embeddings, FTS, RRF, or evaluation implementation exists. |
| Frontend | missing | No Node manifest, web application, typed client, pages, or end-to-end coverage exists. Node and pnpm are unavailable locally. |
| Security | partial | Security invariants are documented; no authentication, workspace authorization, encryption, SSRF validation, redaction, or rate limiting implementation exists. |
| Operations/demo/docs | partial | Docker tooling and pgvector have been verified; no compose app topology, demo, benchmark, deployment, troubleshooting, or final report exists. |

## Phase 0 outcome

The preflight is complete once this document and the verification log are committed.
The Phase 1 walking skeleton is the next executable deliverable. Its first work item is
the pinned Python project, Compose topology, migrations, and an API/worker foundation.
