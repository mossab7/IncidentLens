# Candidate diff inventory

Candidate: `79a7a4ee0fe04f1da8f106d6ea56befbd4c59104`
Accepted base: `3547bd206db17c725e1ce1e5de4d2e15c6646be5`

`git diff --stat 3547bd206db17c725e1ce1e5de4d2e15c6646be5 79a7a4ee0fe04f1da8f106d6ea56befbd4c59104`:

```text
 .dockerignore                                      |   4 +
 .gitignore                                         |   4 +
 backend/app/auth.py                                |  48 +++-
 backend/app/chat_api.py                            |   4 +-
 backend/app/config.py                              |  88 +++++-
 backend/app/main.py                                |  60 ++++-
 backend/app/providers/grafana.py                   |   7 +
 compose.yaml                                       |   2 +
 docs/GRAFANA.md                                    |  52 +++-
 docs/SECURITY.md                                   |  38 ++-
 frontend/e2e/chat.spec.ts                          |  14 +-
 frontend/e2e/credentials.spec.ts                   | 207 ++++++++++++++
 frontend/e2e/fixtures.ts                           |  60 +++--
 frontend/e2e/grafana-outage.spec.ts                |  80 ++++++
 frontend/e2e/grafana-states.spec.ts                |  62 +++++
 frontend/e2e/grafana.spec.ts                       |  91 ++++++-
 frontend/e2e/held-event-stream.ts                  | 148 ++++++++++
 frontend/e2e/incidents.spec.ts                     |  10 +-
 frontend/e2e/investigations.spec.ts                |   8 +-
 frontend/e2e/knowledge-rate-limit.spec.ts          |  40 +--
 frontend/e2e/knowledge.spec.ts                     |  22 +-
 frontend/e2e/overflow.spec.ts                      |   6 +-
 frontend/e2e/phase1.spec.ts                        |   6 +-
 frontend/e2e/roles.spec.ts                         |  56 ++++
 frontend/e2e/selection-races.spec.ts               |  14 +-
 frontend/e2e/theme.spec.ts                         |  14 +-
 frontend/e2e/workspace-identities.spec.ts          |  25 +-
 frontend/src/main.tsx                              | 192 +++++++++++--
 frontend/src/styles.css                            |   3 +
 .../grafana/dashboards/incidentlens-api.json       | 299 +++++++++++++++++++++
 .../dashboards/incidentlens-provider.yaml          |  10 +
 .../provisioning/datasources/prometheus.yaml       |   9 +
 scripts/run-e2e.sh                                 |   8 +-
 scripts/test-grafana-e2e.sh                        | 111 +++++---
 scripts/verify.sh                                  |   1 +
 tests/fixtures/grafana/bootstrap_token.py          |   1 -
 .../grafana/dashboards/incidentlens-api.json       | 299 +++++++++++++++++++++
 tests/fixtures/grafana/docker-compose.yaml         |  34 ++-
 tests/fixtures/grafana/prometheus.yml              |  11 +
 .../provisioning/datasources/prometheus.yaml       |   9 +
 tests/integration/test_auth_security.py            |   1 +
 tests/integration/test_role_authorization.py       | 289 ++++++++++++++++++++
 tests/test_auth_security.py                        |  71 +++++
 tests/test_grafana.py                              |  83 ++++++
 tests/test_metrics.py                              |  27 ++
 tests/test_run_e2e_cleanup.py                      |  29 +-
 46 files changed, 2455 insertions(+), 202 deletions(-)
```

Changed paths from `git diff --name-status 3547bd206db17c725e1ce1e5de4d2e15c6646be5 79a7a4ee0fe04f1da8f106d6ea56befbd4c59104`:

```text
M	.dockerignore
M	.gitignore
M	backend/app/auth.py
M	backend/app/chat_api.py
M	backend/app/config.py
M	backend/app/main.py
M	backend/app/providers/grafana.py
M	compose.yaml
M	docs/GRAFANA.md
M	docs/SECURITY.md
M	frontend/e2e/chat.spec.ts
A	frontend/e2e/credentials.spec.ts
M	frontend/e2e/fixtures.ts
A	frontend/e2e/grafana-outage.spec.ts
A	frontend/e2e/grafana-states.spec.ts
M	frontend/e2e/grafana.spec.ts
A	frontend/e2e/held-event-stream.ts
M	frontend/e2e/incidents.spec.ts
M	frontend/e2e/investigations.spec.ts
M	frontend/e2e/knowledge-rate-limit.spec.ts
M	frontend/e2e/knowledge.spec.ts
M	frontend/e2e/overflow.spec.ts
M	frontend/e2e/phase1.spec.ts
A	frontend/e2e/roles.spec.ts
M	frontend/e2e/selection-races.spec.ts
M	frontend/e2e/theme.spec.ts
M	frontend/e2e/workspace-identities.spec.ts
M	frontend/src/main.tsx
M	frontend/src/styles.css
A	observability/grafana/dashboards/incidentlens-api.json
A	observability/grafana/provisioning/dashboards/incidentlens-provider.yaml
A	observability/grafana/provisioning/datasources/prometheus.yaml
M	scripts/run-e2e.sh
M	scripts/test-grafana-e2e.sh
M	scripts/verify.sh
M	tests/fixtures/grafana/bootstrap_token.py
A	tests/fixtures/grafana/dashboards/incidentlens-api.json
M	tests/fixtures/grafana/docker-compose.yaml
A	tests/fixtures/grafana/prometheus.yml
A	tests/fixtures/grafana/provisioning/datasources/prometheus.yaml
M	tests/integration/test_auth_security.py
A	tests/integration/test_role_authorization.py
M	tests/test_auth_security.py
M	tests/test_grafana.py
A	tests/test_metrics.py
M	tests/test_run_e2e_cleanup.py
```

Grafana E2E blob IDs (must match the independently approved scoped child `2e7b681c63ec558c52aa9222632a5513dee6af92`):

- `frontend/e2e/grafana.spec.ts`: `14ddee7a3a1c119680968903a582a2cc210133eb`; child blob `14ddee7a3a1c119680968903a582a2cc210133eb`; identical: `True`.
- `frontend/e2e/grafana-outage.spec.ts`: `a6df5c38c501d25c4bf5805b20e38601f73f325b`; child blob `a6df5c38c501d25c4bf5805b20e38601f73f325b`; identical: `True`.
