# Local deployment and configuration

**Accepted integration branch:** `feat/phase2-planning` includes release-status candidate
`34a1a1eb3fca0dce89957695ed0477c22e34b15b`.

**Executable product code:** `7ad316b907a04276f1c9c7833fe7501565ce36c4`

**Status:** final product acceptance passed. The full gate passed on executable SHA `7ad316b`.
The README workflow and real-stack Playwright demo passed from a clean clone at docs candidate
`04800748a100f740b9f1237a12c7abeef0c8d286`; see the
[clean-clone result](engineering/evidence/IL-P5-RELEASE-DOCS/04800748a100f740b9f1237a12c7abeef0c8d286/clean-clone-default/RESULT.md).
The release-status candidate `34a1a1e` passed fresh exact-SHA independent testing and review.
See the [final acceptance record](engineering/evidence/IL-P5-FINAL-ACCEPTANCE/34a1a1eb3fca0dce89957695ed0477c22e34b15b/RESULT.md).
This document describes a local deployment workflow, not production approval.

IncidentLens provides reproducible local development and demo Compose configurations. This
document is not a production deployment approval.

## Prerequisites

- Docker Engine with Docker Compose v2.
- Linux or another host that provides Python 3 and `flock` from util-linux for
  `scripts/demo.sh`.
- Internet access the first time Docker builds the application images.

Host-installed Python packages, Node.js, pnpm, and model credentials are not needed to start
the Compose demo. They are needed only for host-side development or optional external
provider use.

Check the tools before starting:

```bash
docker compose version
python3 --version
flock --version
```

## Recommended local workflow

The interactive demo starts the real API, worker, PostgreSQL, frontend, Prometheus, Loki,
and instrumented workload under a unique Compose project:

```bash
scripts/demo.sh up
scripts/demo.sh list
scripts/demo.sh scenario checkout-5xx
```

Open the loopback frontend URL printed by `up`, select the created incident, and start an
investigation. The browser talks to the actual API and SSE stream. Demo telemetry comes
from local Prometheus and Loki containers; the decision provider is deterministic. This
does not validate external model quality.

To rerun after clearing only the authorized demo workspace and local telemetry state:

```bash
scripts/demo.sh reset
scripts/demo.sh scenario checkout-5xx
```

To remove the active demo project and its project-scoped volumes:

```bash
scripts/demo.sh down
```

`reset` deletes only data in the configured demo workspace and local telemetry history.
`down` removes the demo project's containers and volumes. It does not clean unrelated
Compose projects. Do not run these commands while preserving data created in that demo.
The ignored `.incidentlens-demo/` directory stores the active project pointer, generated
mode-600 environment file, lock files, and test artifacts. The runner serializes lifecycle
commands; do not edit or remove its state while the project is active.

For the automated seven-scenario browser run:

```bash
scripts/demo.sh test
```

It starts a fresh isolated project without publishing service ports, waits for Compose
health/readiness, runs the real frontend/API Playwright journey, checks telemetry and
decision-provider outages, then cleans up only that test project. The runner uses the
same scenario manifest as the demo.

## Demo URL, environment, CORS, and readiness

The interactive runner selects three available loopback ports and writes them into a private ignored
environment file for its Compose project. The frontend receives the selected API URL through
`VITE_API_BASE_URL`. The API receives the exact selected frontend origin through
`DEMO_FRONTEND_ORIGIN`; its configuration accepts only a validated loopback HTTP origin in
development demo mode. This keeps the browser's API URL and the API's CORS allowlist in
agreement.

For browser E2E, the browser and frontend share the isolated Compose network and use the
internal `http://api:8000` address. The demo providers use Compose service names. Before
starting the API and worker, the runner reads only its own Compose project's default network,
validates Compose labels and its private CIDR, and supplies that CIDR to the provider
allowlist. Compose assigns the subnet; the runner does not create a custom network or alter
Docker daemon settings.

The runner clears the relevant ambient demo, authentication, and dynamic URL/port overrides
before generating its private configuration, so a shell export cannot silently replace
those demo credentials or URLs. It waits for the
database health check and service health conditions before reporting the frontend URL. API
health is available at `/healthz`; `/readyz` also checks database readiness.

## Basic development Compose stack

To start only the API, worker, PostgreSQL, and frontend:

```bash
docker compose up --build -d
docker compose ps
curl --fail http://localhost:8000/healthz
curl --fail http://localhost:8000/readyz
```

Open <http://localhost:5173>. Default published ports are PostgreSQL `5433`, API `8000`,
and frontend `5173`; the API and frontend mappings are not restricted to loopback in the
base Compose file. Do not expose this development stack to untrusted networks. Its checked-in
credentials and database password are development fixtures only.

Compose interpolation can override host ports using `INCIDENTLENS_DB_PORT`,
`INCIDENTLENS_API_PORT`, and `INCIDENTLENS_FRONTEND_PORT`. The browser API URL must match
the API port through `VITE_API_BASE_URL`. The base API has a fixed local CORS allowlist
including `http://localhost:5173` and `http://localhost:15173`; an arbitrary frontend origin
is not automatically allowed. Use the demo runner for supported dynamic ports and origin
propagation.

The base stack does not start Prometheus, Loki, Grafana, or an embedding service. Providers
are optional until configured. For real local telemetry and browser workflows, use the
instrumented demo.

Stop the base stack and preserve its database volume:

```bash
docker compose down
```

`docker compose down --volumes` deletes this project's named database volume. Use it only
when intentionally discarding the local database.

## PostgreSQL and migrations

PostgreSQL 16 with pgvector is the application database. The API container runs
`alembic upgrade head` before starting. Check readiness after startup:

```bash
curl --fail http://localhost:8000/readyz
```

For a database-only start and explicit migration command:

```bash
docker compose up -d db
docker compose build api
docker compose run --rm --no-deps api ../.venv/bin/alembic upgrade head
```

Migration revisions are in `backend/alembic/versions/`. `alembic downgrade base` removes
the application schema; run it only against a disposable database. The application
verification gate exercises migration lifecycle behavior against disposable PostgreSQL.

## Environment variables

`backend/app/config.py` defines application settings. Compose passes only the variables
shown in `compose.yaml` and its overlays; exporting a provider variable in the host shell
does not by itself configure both the API and worker. For non-demo deployments, add each
needed value to the correct API and worker service environments and use a secret manager
for credentials.

| Variable group | Variables | Use |
| --- | --- | --- |
| Database | `DATABASE_URL` | PostgreSQL connection for API and worker. The image must provide pgvector. |
| Authentication | `SECURITY_MODE`, `WORKSPACE_TOKENS`, `WORKSPACE_ROLE_TOKENS`, `WEBHOOK_WORKSPACE_TOKENS` | Production mode requires valid user and webhook maps and disables development credentials. |
| Development auth | `DEV_WORKSPACE_TOKENS`, `DEV_WORKSPACE_ROLE_TOKENS` | Local-only fixture credentials. Never use in production. |
| Telemetry | `PROMETHEUS_URL`, `PROMETHEUS_ALLOWED_CIDRS`, `LOKI_URL`, `LOKI_ALLOWED_CIDRS` | Server-side Prometheus and Loki destinations. Private addresses require explicit CIDRs. |
| Investigation model | `DECISION_PROVIDER_MODE`, `DECISION_ENDPOINT_URL`, `DECISION_MODEL`, `DECISION_API_KEY`, `DECISION_ALLOWED_CIDRS` | Deterministic, OpenAI-compatible, or Ollama-compatible investigation decisions. |
| Embeddings | `OLLAMA_URL`, `OLLAMA_ALLOWED_CIDRS`, `EMBEDDING_MODEL`, `EMBEDDING_VERSION`, `EMBEDDING_DIMENSIONS` | Workspace knowledge ingestion embeddings. Configure a compatible embedding service. |
| Chat | `CHAT_PROVIDER_MODE` | Deterministic or configured model chat. Provider errors do not silently fall back. |
| Grafana | `GRAFANA_URL`, `GRAFANA_PUBLIC_URL`, `GRAFANA_API_KEY`, `GRAFANA_ALLOWED_CIDRS`, `GRAFANA_WORKSPACE_DASHBOARDS`, `GRAFANA_VARIABLE_LABELS` | Server-configured workspace dashboard discovery and safe links. |

For value formats and security checks, see [Security](SECURITY.md), [Architecture](ARCHITECTURE.md),
and [Grafana](GRAFANA.md). Provider endpoints are deployment configuration, never values
from alert payloads or user-controlled URLs. Secrets must not be committed, returned to
clients, or copied into incident evidence.

## Production boundary

Production authentication accepts configured workspace credentials and fails closed when
required maps or security mode are invalid. However, this repository does not provide
identity issuance, password accounts, invitations, SSO, token rotation, or a production
login UI. The browser uses a deployment-provided bearer credential. A trusted identity
gateway and secure token handoff would need to be supplied and reviewed by the deployment
owner.

The local Compose files are development and verification environments. No clean-clone
production deployment, live external LLM evaluation, or production-scale retrieval benchmark
is claimed. Do not treat a passing local gate as production readiness.
