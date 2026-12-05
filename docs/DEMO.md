# IncidentLens local demonstration

The local demo uses the real IncidentLens API, worker, frontend, PostgreSQL database,
Prometheus and Loki. A small local workload emits bounded `http_requests_total` metrics
and structured log lines. IncidentLens queries those services through its configured
Prometheus and Loki provider adapters. The investigation decision provider is the
built-in deterministic provider; it gathers and cites actual local telemetry, but reports
that root cause remains unconfirmed. This demonstrates evidence collection and the
investigation workflow, not external model quality or production service quality.

## Start the stack

Requirements: Linux, Docker Engine with Compose v2, Python 3.11 and util-linux `flock`.
From the repository root:

```bash
scripts/demo.sh up
scripts/demo.sh list
scripts/demo.sh scenario checkout-5xx
```

Open the frontend URL printed by `up`, select the created incident, and choose
**Investigate**. The UI follows the actual HTTP API and SSE stream and displays the
persisted metrics and log evidence. Provider URLs are internal Compose service names.
The startup script inspects the uniquely labeled Compose default network and supplies
its validated private CIDR to the API and worker allowlists. It does not create custom
networks or subnets. PostgreSQL is not published to the host; API and frontend ports
bind only to loopback and are selected dynamically.

The local demo credentials are development-only: `dev-owner-token` for the `demo`
workspace and `change-me-in-production` for Alertmanager. They are not production
credentials. The script writes a separate generated internal workload token into a
mode-600 ignored state file. Do not copy these values into a production deployment.

## Scenarios

The versioned manifest is `demo/scenarios.json`; it contains exactly seven validated
scenario contracts. Each entry supplies deterministic counter/log inputs, expected metric
and log selectors, first/repeated alert outcomes, investigation status/evidence outcomes,
and its seed/reset behavior. The workload and seeder validate this manifest before use;
the Playwright flow reads the same expected values instead of repeating them in test code.

| Scenario | Instrumented signal |
| --- | --- |
| `checkout-5xx` | Checkout request counter and payment 502 log |
| `checkout-timeout` | Checkout request counter and upstream timeout log |
| `payments-retries` | Payment request counter and retry log |
| `inventory-db-pool` | Inventory request counter and database pool wait log |
| `queue-backlog` | Order worker request counter and queue lag log |
| `catalog-cache` | Catalog request counter and cache fallback log |
| `identity-refresh` | Identity request counter and token refresh failure log |

Scenario activation posts the manifest's log event to the local Loki HTTP API and exposes
the manifest's increasing Prometheus counter with finite `service` and `scenario` labels.
Repeated activation of the same seed identity is deduplicated after its state record has
been persisted. Each manifest seed has an explicit version, and the workload stores the
run ID, scenario ID, seed version, and SHA-256 digest of the complete scenario definition
in the project's `demo_state` volume. A workload restart therefore preserves same-version
deduplication, while changed inputs or a new version under the same run ID publish a
distinct seed. Loki and the local state file do not share a transaction: a crash after Loki
accepts an event but before its state record is persisted can cause a duplicate on retry.
The demo does not claim exactly-once delivery across this failure window; reset recreates
the local Loki container and clears the persisted seed state.

State schema version 1 contained only run/scenario keys and cannot identify the old inputs.
On startup, those entries migrate to version-0 legacy records. The next activation publishes
the current version once, then future retries deduplicate against its version and digest.
Unknown schema versions and malformed records fail closed rather than silently discarding
persisted state.
Alertmanager requests use the manifest's stable fingerprint template, so repeated delivery
deduplicates the same incident.

## Reset and cleanup

```bash
scripts/demo.sh reset
scripts/demo.sh scenario checkout-5xx
scripts/demo.sh down
```

Reset uses the authenticated `POST /api/v1/demo/reset` route. It is disabled by default and rejected in production. It derives identity only from configured bearer credentials, requires the owner role for the configured demo workspace and an explicit confirmation value, and refuses to delete the workspace while an investigation is queued or running. A repeated reset succeeds if the demo workspace is already absent; it does not recreate the workspace. Other valid but underprivileged or wrong-workspace requests retain the API’s ordinary quota behavior before denial. Database
foreign-key cascades remove only that workspace's data. The workload counters are reset
and persisted seed keys are reset, and the demo project's Loki container is recreated to
clear its local log history. If a reset is interrupted, rerun it; both steps are safe to
repeat. `down` removes only the active unique Compose project and its project-scoped
database and workload-state volumes.

The `up`, `down`, `scenario` and `reset` commands serialize through a manager lock; seed
and reset also share a per-project lock. Both lock waits are bounded to five minutes.
`up` reserves the current-project pointer before creating containers, so an interrupted
startup remains discoverable and a later `up` refuses to orphan it; use `down` to recover
that project. The kernel releases locks after process termination, while the small lock
files remain in the ignored state directory so concurrent processes always lock the same
inode.

## Automated real-stack demo

Run the same seven scenarios in a fresh isolated Compose project with the real frontend
and Playwright browser:

```bash
scripts/demo.sh test
```

This command publishes no service ports, uses Compose's project-scoped default network,
waits for database migrations and service health, then exercises alert ingestion and
idempotency, UI investigation creation, SSE completion, and persisted metrics/log
citations for all seven scenarios. It then stops the demo project's Prometheus and Loki
containers and runs a real browser flow proving telemetry outages produce an inconclusive
result with explicit unknowns and no fabricated evidence. A final browser flow configures
the worker to call a local HTTP endpoint that returns 503 and verifies that the failed
investigation has no fabricated finding or evidence. This checks outage handling, not
successful external LLM operation. The suite also checks malformed/unknown scenario
requests, unauthorized reset, cross-workspace reset, and invalid reset confirmation.
PostgreSQL integration tests cover reset workspace boundaries, concurrent/repeated reset,
and the active-investigation guard and investigation-creation race.

`./scripts/verify.sh` runs this isolated demo browser flow as part of the full acceptance
gate. The demo uses local instrumented fixtures and the deterministic decision provider;
external Prometheus, Loki, Grafana, and LLM service behavior is not claimed as verified.
