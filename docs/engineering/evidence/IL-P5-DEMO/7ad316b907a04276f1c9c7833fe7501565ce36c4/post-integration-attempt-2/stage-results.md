# Stage results — exact candidate 7ad316b907a04276f1c9c7833fe7501565ce36c4

Command: `timeout --signal=TERM --kill-after=30s 1200s ./scripts/verify.sh`
Exit code: **0**. Execution: 2026-12-05T22:10:29Z–2026-12-05T22:19:46Z.

- Ruff format/check: passed (`All checks passed!`).
- Strict mypy: passed (36 source files).
- Backend unit tests: 224 passed.
- PostgreSQL integration tests: 84 passed.
- Frontend lint, TypeScript check, and production build: passed.
- Docker Compose configuration and API/worker/frontend builds: passed.
- General real Compose Playwright suite: 24/24 passed.
- Grafana role authorization integration tests: 7 passed.
- Grafana browser suite: `grafana.spec.ts` 1/1, `grafana-states.spec.ts` 1/1, `grafana-outage.spec.ts` 2/2 passed. The spec that hung in the previous integrated run passed in 3.7s; the hang did not recur.
- Seven-scenario real Compose demo: 1/1 passed.
- Telemetry outage and model outage real browser scenarios: 1/1 each passed.
- Interactive host-origin real browser regression: 1/1 passed.
- Agent workflow document validation: valid.
- Candidate SHA before/after: unchanged at `7ad316b907a04276f1c9c7833fe7501565ce36c4`; fresh tester worktree clean.
- Cleanup: run-owned containers/networks were removed. `il7fresh7d_postgres_data` was preserved. The parent supervisor confirmed no run-owned containers or networks remained.
