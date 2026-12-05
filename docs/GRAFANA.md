# Grafana dashboard discovery

IncidentLens can search a configured Grafana server and return links to a deployment-owned dashboard allowlist.

Set these server-side environment variables on the API process:

```dotenv
GRAFANA_URL=http://grafana:3000
GRAFANA_PUBLIC_URL=https://grafana.example.com
GRAFANA_ALLOWED_CIDRS=172.20.0.0/16
GRAFANA_API_KEY=<Grafana service-account token>
GRAFANA_WORKSPACE_DASHBOARDS={"demo":["payments_42"]}
GRAFANA_VARIABLE_LABELS=service,team
```

`GRAFANA_URL` is used only by the API process. It must point to the Grafana API origin, with an optional base path and no credentials, query, or fragment. All resolved addresses must be globally routable or fall in `GRAFANA_ALLOWED_CIDRS`; private destinations require an explicit CIDR. The API pins the validated DNS address for the request and does not follow redirects or use proxy environment variables.

`GRAFANA_PUBLIC_URL` is the trusted browser origin. It must use HTTPS except for loopback development URLs and must not contain credentials, query, fragment, path traversal, or duplicate path separators. Returned dashboard URLs are built from this configured origin and validated dashboard UIDs. Upstream URLs and slugs are discarded.

`GRAFANA_API_KEY` is a secret service-account token and is never returned to clients or written to incident data. `GRAFANA_WORKSPACE_DASHBOARDS` is a JSON object mapping workspace slugs to arrays of dashboard UIDs. `GRAFANA_VARIABLE_LABELS` is a comma-separated allowlist of incident label names. Only allowlisted string labels up to 128 characters are forwarded as encoded `var-*` parameters.

The discovery endpoint is `GET /api/v1/incidents/{incident_id}/grafana/dashboards`; `q` is optional and is limited to 100 characters. Missing or invalid configuration returns HTTP 503 with no links.

## Self-monitoring dashboard and isolated browser check

The provisioned `IncidentLens API` dashboard reads request rate, p95 latency, API scrape
status, and scrape age from the `incidentlens-prometheus` datasource. Prometheus must scrape
both the API (`job_name: incidentlens-api`, `/metrics`) and itself (`job_name: prometheus`) so
the dashboard can show provider scrape status. An API scrape value of `0` is shown as an API
scrape failure; absent samples show `No scrape data`. The Prometheus self-scrape panel shows
provider health. Scrape age turns yellow at 30 seconds and red at 60 seconds or above, the
explicit stale threshold. A Grafana panel query error remains visible as a datasource/provider
error and is distinct from absent data and stale samples.

Run `scripts/test-grafana-e2e.sh` for the real local fixture. It starts PostgreSQL and Grafana,
creates an ephemeral Viewer service-account token, then starts the API, frontend, Prometheus, and
Playwright check on a unique Compose project. Compose creates separate project-scoped `base` and
`e2e` networks with its default IPAM; the script does not select or create custom subnets. After
Compose creates those networks, the script inspects only their project-labeled records, validates
their private non-overlapping CIDRs, and passes those exact CIDRs to the API as its Grafana
allowlist. Grafana and PostgreSQL receive dynamically selected loopback-only host ports. The API,
frontend, Prometheus, and browser test have no host-published ports. API readiness waits for
migrations before the PostgreSQL HTTP checks run. Cleanup removes only the unique test project
and its database volume. The script prints the dynamically selected loopback ports and derives
the Grafana allowlist from those project networks.

The browser check observes live request metrics through Prometheus, verifies an empty series and a
scrape-failure value after stopping the fixture API, and evaluates the dashboard's scrape-age
expression at a deterministic future timestamp to cover the 60-second stale threshold without a
wall-clock sleep. It then stops the fixture Prometheus service and checks that Grafana returns a
datasource error without echoing the test credential. These checks use only the disposable fixture.
# Grafana dashboards

IncidentLens only builds links from the deployment-configured trusted public Grafana origin and
the dashboard UID allowlist for the authenticated workspace. The frontend does not accept Grafana
URLs or dashboard UIDs from users.

## IncidentLens self-monitoring

`observability/grafana/dashboards/incidentlens-api.json` is a read-only provisioned dashboard
with API request rate by normalized route, p95 request latency, API scrape status, and scrape data
age. The dashboard uses the datasource UID `incidentlens-prometheus`. It displays explicit no-data
values when the API has not been scraped or has no recent traffic. Mount
`observability/grafana/dashboards` read-only at `/var/lib/grafana/dashboards`; the dashboard provider
at `observability/grafana/provisioning/dashboards/incidentlens-provider.yaml` scans that directory.
Mount that provider file read-only at
`/etc/grafana/provisioning/dashboards/incidentlens-provider.yaml`, and mount
`observability/grafana/provisioning/datasources/prometheus.yaml` read-only at
`/etc/grafana/provisioning/datasources/prometheus.yaml`.

Configure Prometheus to scrape the API's `/metrics` endpoint and configure Grafana's datasource
to point at that Prometheus service. Add `incidentlens_api` to each intended workspace entry in
`GRAFANA_WORKSPACE_DASHBOARDS` to expose the dashboard link. The API serves that link through
`GET /api/v1/monitoring/dashboard` only when the authenticated workspace's UID allowlist includes
it. Missing Grafana configuration or an unallowlisted workspace is reported as unavailable.

Metrics use route templates, HTTP methods, and bounded status codes. They must never use raw
request paths, IDs, credentials, or incident content as labels. Do not expose `/metrics` outside
the trusted monitoring network without an explicit access control layer.
