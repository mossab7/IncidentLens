# IncidentLens

IncidentLens is an observability and AI-assisted incident investigation application. It
receives Alertmanager events, keeps incidents and investigations scoped to workspaces, and
collects metrics, logs, and knowledge through configured provider adapters. Investigations
store evidence and provenance and distinguish observations from unconfirmed hypotheses.

> **Project status:** accepted integration branch **feat/phase2-planning** is at
> **d772c9d97f7add1c8180016f42ae3c452382fb4a**; its executable product code passed the full
> gate at **7ad316b907a04276f1c9c7833fe7501565ce36c4**. Release documentation candidate
> **dde616de295f4eec29c709d25742957a9a890819** passed independent tester/reviewer checks and
> is integrated at d772. The fresh-clone local demo passed at docs candidate **04800748**.
> Final release status reconciliation and overall acceptance remain pending. Live external
> provider behavior and production deployment are unverified; IncidentLens is not
> production-ready. See the
> [release status](docs/RELEASE_STATUS.md) for evidence and limitations.

## Capabilities

- FastAPI API and persistent worker backed by PostgreSQL 16 with pgvector.
- React and Vite operations UI for workspace incidents, investigation progress, findings,
  evidence, knowledge, chat, and configured Grafana links.
- Alertmanager ingestion with fingerprint-based deduplication and incident lifecycle
  handling.
- Prometheus and Loki adapters with bounded requests and destination validation.
- Workspace-scoped knowledge ingestion and lexical, vector, and hybrid retrieval.
- Bounded registered investigation tools and structured, evidence-backed findings.
- Replayable server-sent events (SSE) for investigation and chat progress.
- Deterministic investigation and chat providers for local development and testing.
- Configurable OpenAI-compatible and Ollama provider paths. Live external model behavior
  has not been validated for this release snapshot.

The local demonstration uses real IncidentLens HTTP APIs, PostgreSQL, frontend,
Prometheus, and Loki with an instrumented workload. Investigation decisions use the
deterministic provider; this verifies evidence collection and application behavior, not
external model quality.

## Run the local demonstration

Requirements: Docker Engine with Compose v2, Python 3, and flock from util-linux. From the
repository root:

```bash
scripts/demo.sh up
scripts/demo.sh list
scripts/demo.sh scenario checkout-5xx
```

Open the loopback frontend URL printed by up, select the incident, and choose
**Investigate**. The script creates an isolated Compose project, chooses available loopback
ports, and writes generated configuration into the ignored .incidentlens-demo directory.
The UI uses the matching API URL and configured demo CORS origin. See
[Demo](docs/DEMO.md) for all seven scenarios and expected behavior.

To reset only the demo workspace and its local telemetry state, then remove the demo project:

```bash
scripts/demo.sh reset
scripts/demo.sh down
```

Reset removes data only from the configured demo workspace. Down removes that isolated
demo project's containers and volumes. Do not use either command if you need to keep that
demo data.

scripts/demo.sh test runs the automated seven-scenario real-stack browser flow in a
disposable Compose project. ./scripts/verify.sh includes it in the complete repository
gate.

## Local development stack

For the basic API, worker, PostgreSQL, and frontend stack:

```bash
docker compose up --build -d
docker compose ps
curl --fail http://localhost:8000/healthz
curl --fail http://localhost:8000/readyz
```

Open http://localhost:5173. API startup applies Alembic migrations to the configured
database. The base stack uses development credentials and does not start Prometheus or Loki;
use the instrumented demo above for the complete local incident workflow. The base Compose
file publishes API and frontend ports on the host network and contains development-only
credentials. Keep it on a trusted machine and do not expose it as a deployment.

To stop the base stack and preserve its database volume:

```bash
docker compose down
```

Removing volumes deletes the local database. Use docker compose down --volumes only when
you intentionally want to discard that data.

## Verify and evaluate

The full repository gate is:

```bash
timeout 1200 ./scripts/verify.sh
```

The gate covers Python formatting, lint and strict typing; unit and real-PostgreSQL
integration tests; frontend checks and build; Compose validation/build; and isolated browser,
Grafana, demo, and agent-setup checks. See [quality gates](docs/engineering/QUALITY_GATES.md).

Run the deterministic finding evaluation without a database or external model:

```bash
uv run python scripts/evaluate_findings.py --offline --strict
PYTHONPATH=backend uv run pytest tests/test_finding_evaluation.py -q
```

The retrieval benchmark requires a disposable PostgreSQL database with pgvector. Follow
the setup and cleanup guidance in [retrieval evaluation methodology](docs/evaluation/retrieval-methodology.md).
The checked-in synthetic benchmark reports lexical Recall@5 of 0.1, vector Recall@5 of 0.9,
and hybrid Recall@5 of 0.9. It does not show hybrid outperforming vector search or establish
production retrieval quality.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Local deployment and configuration](docs/DEPLOYMENT.md)
- [Security configuration](docs/SECURITY.md)
- [Seven-scenario demo](docs/DEMO.md)
- [Grafana integration](docs/GRAFANA.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Release status and verification evidence](docs/RELEASE_STATUS.md)
