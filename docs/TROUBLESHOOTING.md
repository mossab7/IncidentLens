# Troubleshooting

These instructions apply to the local Compose and demo workflows. Do not use broad Docker
cleanup commands to diagnose one IncidentLens project.

## The Compose command is unavailable

Install and start Docker Engine, then confirm the Compose v2 plugin responds:

```bash
docker compose version
docker info
```

The demo runner also needs Python 3 and flock from util-linux:

```bash
python3 --version
flock --version
```

## The base stack does not become ready

Inspect only the default Compose project:

```bash
docker compose ps
docker compose logs --tail=100 db api worker frontend
```

The API runs database migrations before starting the HTTP server. The database health
check uses PostgreSQL readiness, and the API readiness endpoint also checks the database:

```bash
curl --fail http://localhost:8000/healthz
curl --fail http://localhost:8000/readyz
```

If a mapped port is occupied, stop only the service you own or change the host port
variables documented in [Deployment](DEPLOYMENT.md). When changing the API port, update
`VITE_API_BASE_URL` to the same API origin. The base API has a fixed CORS allowlist; use
the demo runner for supported dynamically assigned browser origins.

## The interactive demo reports no active project

Start the demo first:

```bash
scripts/demo.sh up
scripts/demo.sh list
```

The runner stores its active project pointer and generated configuration in the ignored
.incidentlens-demo/ directory. If startup fails, its exit handler tries to clean up that
project. When cleanup succeeds, it removes the generated environment and active pointer.
When cleanup fails, it retains the pointer and writes a project-specific .cleanup-pending
marker and cleanup log. Inspect those files and verify the project name before retrying
cleanup with scripts/demo.sh down; that command removes the demo project's volumes. An
abrupt termination before cleanup runs may also leave project state behind. Do not delete
the state directory manually while a project may still be running.

## The browser opens but API requests fail

For the base development stack, use the supported local frontend and API origins described
in [Deployment](DEPLOYMENT.md). A custom frontend port is not automatically added to the
base API's CORS allowlist.

For the interactive demo, use the exact loopback frontend URL printed by
`scripts/demo.sh up`. The runner selects the API and frontend ports, passes the API URL to
Vite, and adds the selected frontend origin to the development demo CORS allowlist. Do not
replace that generated environment with stale shell exports. For automated browser tests,
the frontend uses the Compose-internal API address and no host port is published.

## An incident or telemetry signal is missing

Check that the chosen scenario exists and that its seed command completed:

```bash
scripts/demo.sh list
scripts/demo.sh scenario checkout-5xx
```

Scenario IDs and expected metric/log signals are in `demo/scenarios.json`. The workload
publishes metrics to the local Prometheus service and structured logs to Loki. The
Alertmanager-compatible route receives the alert. A repeated seed with the same run and
scenario identity is intentionally deduplicated.

If a provider is unavailable, check API and worker configuration and readiness. Private
telemetry destinations require the corresponding explicit allowed CIDR. Provider failures
are reported as unavailable evidence; they do not create fabricated telemetry.

## A model-backed investigation or chat turn fails

The local demo uses the deterministic provider and does not need model credentials. A
configured model provider requires its mode, endpoint, and model as described in
[Deployment](DEPLOYMENT.md). DECISION_API_KEY is optional and is sent only on the
OpenAI-compatible path when configured; the Ollama path sends no authorization header.
Private endpoints require an explicit allowed CIDR. The application bounds time, response
size, and investigation tool rounds. A configured provider error is terminal; it does not
silently switch to deterministic output.

Check the provider's health and the API/worker logs. Remove or redact credentials before
sharing logs, request data, or test artifacts.

## Knowledge ingestion cannot create embeddings

Knowledge ingestion calls the configured Ollama-compatible embedding service. Verify that
the API can reach the configured endpoint and that `OLLAMA_ALLOWED_CIDRS` includes a private
destination when applicable. Keep the configured embedding model, version, and dimensions
consistent with persisted vectors. The retrieval benchmark's token-hash embedding is a test
fixture, not a deployment embedding service.

## A migration fails

Check the database health and the API log tail. Do not run downgrade commands against a
database containing data you need. Migration lifecycle tests create disposable PostgreSQL
databases; local data cleanup is a separate, deliberate action.

## Browser or full-gate output is missing

Run the documented command and retain its exit code and logs. A build, unit test, or
service-level test does not replace the real Compose/browser suites:

```bash
scripts/demo.sh test
timeout 1200 ./scripts/verify.sh
```

The full gate can take several minutes and requires Docker resources. Run only one full
Compose verification at a time on a constrained host. The demo runner uses a unique Compose
project and cleans up its own containers and volumes after the test. If a command is
interrupted, record it as incomplete; do not report it as passed.

## More information

- [Deployment and configuration](DEPLOYMENT.md)
- [Security boundaries](SECURITY.md)
- [Demo behavior and reset safety](DEMO.md)
- [Known environment issues](KNOWN_ISSUES.md)
- [Quality gates and latest evidence](engineering/QUALITY_GATES.md)
