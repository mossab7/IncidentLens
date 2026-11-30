# IL-P3-GRAFANA exact-SHA tester report

- Candidate: `056efb1091c5764c20992eb04e0b924fd2518bdd`
- Parent: `c627b465c05dcf9e73f5b35ba492e3856189a382`
- Worktree: `/tmp/incidentlens-p3-grafana-clean`
- Start: `2026-11-30T23:54:09Z`; bounded partial checks ended at `2026-11-30T23:55:33Z`.
- Result: **FAIL / NOT APPROVED**. The supervisor relayed the independent reviewer’s rejection: the fixture exposes Grafana's admin surface on all host interfaces. No full `verify.sh` or Grafana E2E was run after that instruction; this SHA must not receive a PASS or be merged.

## Checks completed on the exact SHA

- Ruff check: PASS (`ruff-check.log`).
- Ruff format check: PASS (`ruff-format.log`).
- Strict mypy: PASS, 33 source files (`mypy.log`).
- Focused Grafana/provider/decision unit tests: PASS, 45 tests (`focused-unit.log`).
- Frontend lint: PASS; TypeScript check (`pnpm test`): PASS; production build: PASS. The host has no Corepack, so these ran in the repository's Node 22 frontend image (`frontend-docker-*.log`).
- API integration tests were attempted without the required `TEST_DATABASE_URL` and failed at fixture setup (45 unrelated unit passes and 8 integration setup errors); see `focused-pytest-corrected.log`. Full PostgreSQL integration gate was not run after supervisor stop instruction.
- Grafana real-stack E2E and full `timeout 1200 ./scripts/verify.sh`: NOT RUN, per supervisor instruction not to test-pass the rejected SHA. Thus no claim is made for seeded API token, Grafana `/api/search`, or allowlisted `payments_42` link rendering.

The initial frontend container attempts failed because Docker's predefined address pools were exhausted. The rerun used an explicitly selected free `10.240.0.0/24` subnet and a tester-owned external network; all frontend checks then passed. The Grafana fixture's own network selection was not exercised. The task-owned project volume and network were removed. No unrelated Docker resources were pruned or removed.

See `commands.log` and per-command logs for exact invocations, timestamps, and exit codes. The first focused pytest invocation lacked `PYTHONPATH=backend`; its corrected retry is recorded separately. The original `pnpm test --run` form is not applicable because the repository's `test` script is `tsc -b`; the corrected `pnpm test` passed.
