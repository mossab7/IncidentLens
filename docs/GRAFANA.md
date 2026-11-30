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

## Isolated real Grafana and browser check

Run `scripts/test-grafana-e2e.sh`. It starts a temporary Grafana 11.6.0 instance with two provisioned dashboards, creates an ephemeral Viewer service-account token, starts a fresh PostgreSQL/API/frontend stack on a unique Compose project and network, runs the Playwright real-path check, then removes the project and its database volume. Grafana's host port binds only to `127.0.0.1`; the API and browser test reach it over the isolated Compose network. The script selects and prints an unused `/24` from `10.240.0.0/16`; set `GRAFANA_TEST_CIDR` to override it or `GRAFANA_HOST_PORT` to avoid a local port conflict. The token is kept in a mode-600 temporary file inside the worktree and deleted on exit.
