# IncidentLens — Project State Summary

**Snapshot:** 2026-12-01 18:25:06 UTC
**Primary branch / commit:** `feat/phase2-planning` / `3487852371b167516b684f6133f50a70ed2f1ba8`
**Accepted product integration in snapshot:** `e2561025287789aa9237af1334f121689dbce552`
**Point-in-time only; project work continues.** No tests were run for this report. Full analysis and evidence: [PROJECT_STATE_REPORT.md](PROJECT_STATE_REPORT.md). Requirements matrix: [REQUIREMENTS_COVERAGE.md](REQUIREMENTS_COVERAGE.md).

## Readiness

IncidentLens is a functioning local-development observability and investigation platform, but the product is **incomplete and not production-ready**. The repository contains a real FastAPI API, PostgreSQL/pgvector, a persistent worker, React/Vite interface, Alertmanager ingestion, Prometheus/Loki adapters, knowledge retrieval, deterministic and configured LLM providers, evidence-backed findings, persisted chat, SSE, and safe-configured Grafana discovery.

The last integrated full gate recorded for code SHA `e2561025287789aa9237af1334f121689dbce552` was `timeout 1200 ./scripts/verify.sh`, exit 0: 111 unit tests, 49 PostgreSQL integration tests, 3 real Compose Playwright E2E tests, frontend/static/Compose/workflow checks. Evidence is in `docs/engineering/evidence/IL-P4-UI-HISTORY-API/e2561025287789aa9237af1334f121689dbce552/POST_INTEGRATION_GATE.txt`. It demonstrates local Compose startup and core journeys, not fresh-clone deployment or production operations.

## What works

- Workspace bearer authentication and tenant-scoped incident APIs.
- Idempotent Alertmanager delivery and incident lifecycle, including resolve/refire.
- Queued background investigations using bounded registered tools, persisted evidence, structured findings and SSE progress.
- PostgreSQL full-text + pgvector hybrid retrieval with source provenance.
- Deterministic CI/demo provider path and optional bounded OpenAI-compatible/Ollama paths.
- Persisted workspace-scoped chat with evidence citations and reconnect/replay.
- Incident operations UI (create/list/filter/detail/resolve) and real Compose browser coverage.
- Backend investigation history pagination; this API is integrated, but not yet presented as a complete UI workflow.

## Main gaps

- Operational UI still lacks investigation history/detail/evidence presentation, knowledge management, full SSE disconnected/reconnect UX, theme persistence and final accessibility acceptance.
- Mandatory request body, Alertmanager payload, investigation admission and shared rate limits remain unimplemented.
- The required instrumented seven-scenario demo/reset package is pending.
- Final clean-clone install/deployment/troubleshooting documentation is pending. `README.md` in the snapshot is only a title.
- UI hardcodes the development bearer token; production API mode requires separate production credentials. Production UI identity is not complete.
- The investigation worker has no lease/reclaim flow for a hard process crash after marking a job `running`.
- External live model/provider quality and production-scale retrieval are not established.

## Coverage

The established fixed denominator is 16 mandatory product requirements from `docs/ROADMAP.md` (R-01–R-16). Twelve are fully implemented, independently verified and integrated (75%); R-12 UI and R-13 security are partial; R-14 demo and R-16 final release docs are incomplete. R-15 evaluation is complete in task/evidence/source state, although `PRODUCT_STATUS.md` still incorrectly marks it partial. Recommended chat/Grafana R-17 is integrated; R-18 expanded roles/dashboard remains optional and unfinished.

## Current priorities at snapshot

1. Complete investigation history/detail/evidence UI and real SSE reconnect/replay browser coverage, then knowledge UI and accessibility/theme work.
2. Implement the remaining request/payload/admission/rate limits with PostgreSQL concurrency and migration lifecycle tests.
3. Build the instrumented deterministic demo and reset/scenario workflow.
4. Complete the clean-clone README/release docs and verify them from a fresh checkout.
5. Run final integrated E2E and independent acceptance at the release SHA.

At report time, UI-investigations and security-limits implementation agents were active in isolated worktrees. Their work is not accepted until exact-SHA tester and reviewer gates pass. The original roadmap remains authoritative.
