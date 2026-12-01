# IL-P3-GRAFANA independent tester report

- Status: **PASS**
- Candidate: `baadce5a0819921fd5f0dc3fc8dee96c17c359a7`
- Required base: `a43191ec243bbc77cb9de94e57f910987b17859e`
- Fresh detached worktree: `/tmp/incidentlens-p3-grafana-e2e-fresh`
- Final candidate verification: `git rev-parse HEAD` returned the exact candidate SHA; `git status --short --branch` showed detached HEAD with no worktree changes.
- Evidence collected: 2026-12-01 UTC. Each invocation and start/end time is in `commands.tsv`; complete stdout/stderr is in the matching `.log` files.

## Results

- **PASS** — `timeout 1200 ./scripts/verify.sh` (exit 0, 2026-12-01 00:11:26–00:12:55 UTC), run with a temporary Docker CLI wrapper that assigned the generic integration project `10.254.131.0/24` and its nested `incidentlens-e2e` project `10.254.132.0/24`. Both subnets were checked against current Docker networks before use. The wrapper also supplied explicit Compose service aliases after a bounded preflight found this Docker/Compose environment did not attach the `db` alias by default. The gate passed formatting, lint, mypy (33 source files), 93 unit tests, 33 PostgreSQL integration tests, frontend install/lint/test/build, Compose config/build, and workflow docs. Its Playwright run reported **2 passed**, covering chat and Phase 1 journeys; Grafana-tagged coverage was excluded by the candidate’s generic E2E script.
- **PASS** — `GRAFANA_TEST_CIDR=10.254.128.0/24 timeout 900 ./scripts/test-grafana-e2e.sh` (exit 0, 2026-12-01 00:06:39–00:07:29 UTC). The subnet was unused before launch. This started the fixture’s pinned real Grafana image; Playwright reported **3 passed**, including real HTTP Grafana discovery plus chat and Phase 1 journeys.

## Infrastructure retries and limits

The unmodified generic gate first exited 2 because Docker’s predefined pools were exhausted; a separate non-Grafana browser run exited 1 for the same reason. A first isolated-subnet retry got through the database integration tests (33 passed) but the nested E2E project reused the integration subnet and collided. The first wrapper retry then exposed the missing `db` alias. These failed attempts and logs are retained in this directory. The successful full gate used a corrected temporary wrapper, and a bounded DNS preflight resolved `db` to `10.254.131.2` before the rerun. No candidate source or test files were edited.
