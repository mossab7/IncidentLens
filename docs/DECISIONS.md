# Decisions

## ADR-001: Modular monolith with async FastAPI and separate worker

**Status:** accepted (2026-11-29)

The initial service will use FastAPI with SQLAlchemy/Postgres, and a separate worker
process against the same persistent job store. This keeps deployment small while making
restart recovery and background investigation execution explicit.

## ADR-002: Deterministic investigation mode uses the production tool loop

**Status:** accepted (2026-11-29)

Demo and CI will use a deterministic decision provider that requests tools and consumes
their evidence through the same orchestrator used by live providers. It will not inject a
canned final finding.

## ADR-003: Retrieval is hybrid and workspace-bound

**Status:** accepted (2026-11-29)

Knowledge retrieval will combine pgvector semantic search, PostgreSQL full-text search,
and reciprocal-rank fusion. Every retrieval query is constrained by workspace identity and
provenance is retained with evidence.
