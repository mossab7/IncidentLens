# Independent exact-SHA verification

- Candidate: `a43191ec243bbc77cb9de94e57f910987b17859e`
- Worktree: `/tmp/incidentlens-p3-grafana-clean-repair`
- Start: `2026-11-30T23:58:08Z`
- Finish: `2026-12-01T00:01:41Z`
- Candidate source remained unchanged; only this evidence directory is untracked.

## Results

- Focused Grafana/provider unit tests: **PASS**, `PYTHONPATH=backend uv run pytest tests/test_grafana.py tests/test_providers.py -q` — 31 passed.
- Ruff check and format: **PASS**.
- Mypy: **PASS**, 33 source files.
- Full unit suite in `verify.sh`: **PASS**, 93 passed.
- PostgreSQL integration suite in `verify.sh`: **PASS**, 33 passed. This includes the Grafana discovery API workspace-scope/query-bound test. `TEST_DATABASE_URL` was set by `make test-integration` to the disposable project DB and `PYTHONPATH=backend` was used.
- Frontend lint, `pnpm test` (the configured `tsc -b --pretty false`), and production build: **PASS** in the pinned Node 22 container fallback.
- Compose configuration and API/worker/frontend image builds: **PASS**.
- Full `timeout 1200 ./scripts/verify.sh`: **FAIL**, exit 1 at the generic `scripts/run-e2e.sh` Playwright step. `e2e/grafana.spec.ts` is now part of that generic suite, but its Phase 1 Compose fixture has no Grafana service/config, so the endpoint returns 503 where the spec expects 200. The other two generic Playwright specs passed. See `verify-full.log` around lines 590–630.
- Dedicated `timeout 900 ./scripts/test-grafana-e2e.sh`: **PASS**, exit 0; all 3 Playwright specs passed against the pinned Grafana image and real HTTP `/api/search` fixture.
- Loopback port binding runtime check: **PASS**. The dedicated script calls `docker compose port grafana 3000`, requires the result to begin `127.0.0.1:`, and exits nonzero otherwise. The run exited 0; it selected host port `59169` and fixture network `10.240.0.0/24`.

## Gate judgment

The Grafana-specific implementation and fixture passed their dedicated real-provider/browser gate. The exact candidate is **not fully approved** because the repository-wide gate fails when the generic Phase 1 E2E picks up the Grafana spec without its required Grafana fixture. Recommend a narrow test-harness isolation fix so the generic E2E and dedicated Grafana E2E each run with their own fixtures, then rerun the exact-SHA full gate. No acceptance criteria were changed.

## Logs

- `commands.log` — UTC command start/end timestamps and exit codes.
- `focused-grafana-unit.log`, `ruff-check.log`, `ruff-format.log`, `mypy.log`.
- `frontend-lint.log`, `frontend-test.log`, `frontend-build.log` — direct host attempts, which could not start because host pnpm/Node are absent.
- `verify-full.log` — full gate, including successful pinned-container frontend checks and the generic E2E failure.
- `grafana-e2e.log` — dedicated fixture and Playwright output.
