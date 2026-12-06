# Read-only infrastructure status

Snapshot: 2026-12-04T11:46:15Z
Worktree: /tmp/incidentlens-phase2
Product branch: feat/phase2-planning
No containers, networks, or processes were started, stopped, or modified during this check.

## Docker observations

| Command | Exit | Result |
|---|---:|---|
| timeout 10s docker info --format '{{json .DefaultAddressPools}}' | 0 | null |
| timeout 10s docker network ls --format '{{.Name}} {{.Driver}}' | wc -l | 0 | 46 networks |
| timeout 10s docker ps --format '{{.Names}} {{.Status}}' | 0 | Four existing project database containers are still Up |

Existing active containers observed: il-theme-tester-base-db-1 (19 hours), il-knowledge-00448-integrated-base-db-1 (23 hours), incidentlens-p4-ui-history-api-db-1 (2 days), incidentlens-chat-r3-tester-db-1 (2 days). The network inventory also includes networks from multiple prior IncidentLens verification projects and unrelated projects. Ownership and intended lifetime cannot be established from this read-only inventory, so none were touched.

Historical independent verification reports still record Docker failure: default Compose network allocation returned “all predefined address pools have been fully subnetted”; the Docker recovery budget remains 4/3. This snapshot does not establish that a new project network can be allocated. No network allocation probe was run because that would mutate Docker state and consume another recovery attempt.

## PostgreSQL observations

| Command | Exit | Result |
|---|---:|---|
| check only whether TEST_DATABASE_URL is set | 0 | Not set |
| timeout 5s pg_isready -h 127.0.0.1 -p 5432 | 0 | Server accepts connections |
| pg_lsclusters | 0 | PostgreSQL 15 main cluster is online, owned by system user postgres |

The localhost PostgreSQL cluster is not configured as the IncidentLens disposable test database, and no TEST_DATABASE_URL is available. No database connection, migration, or mutation was attempted.

## Scheduling result

The remaining mandatory product verification depends on an isolated Compose stack and cannot be safely advanced with the observed state. Existing active containers/networks may belong to other runs. Required external action: provide an isolated Docker daemon/project capacity with a free default network allocation, or have the owner of those resources release verified obsolete networks/containers. Do not clean or stop resources based only on this inventory.
