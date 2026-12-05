# Independent tester result — interrupted/blocked

- Candidate SHA: `3baebb4c14a3fdf803c8fe9eedc30dd4cbd06612`
- Tree SHA: `d9a0ed97f1ae957e756033a44798c8dc3d637a38`
- Started: `2026-12-03T10:10:02Z`
- Ended: `2026-12-03T10:11:29Z`
- Command: `timeout 1200 ./scripts/verify.sh`
- Overall process exit: `1`
- Classification: `BLOCKED / INTERRUPTED BY TEST INFRASTRUCTURE CONFIGURATION`; this is not an overall candidate PASS or product FAIL.
- Full log: `verify.log`; command metadata: `RUN.txt`.

## Completed segments (as observed in the log)

- `uv run ruff format --check backend tests`: completed successfully (`70 files already formatted`).
- `uv run ruff check backend tests`: completed successfully (`All checks passed!`).
- `PYTHONPATH=backend uv run mypy backend/app`: completed successfully (`Success: no issues found in 35 source files`).
- `PYTHONPATH=backend uv run pytest tests -q --ignore=tests/integration`: exit 0, `113 passed in 4.60s`; log also emitted a pending-task warning from `test_real_read_timeout_is_enforced`.
- `make test-integration`: exit 0, `59 passed in 35.85s` against the disposable Compose PostgreSQL instance.
- Frontend `pnpm lint` via pinned container: completed successfully; the script advanced to the next gate.
- Frontend `pnpm test` via pinned container: completed successfully; package script is `tsc -b --pretty false` (typecheck, not a browser test suite).
- Frontend `pnpm build`: exit 0; Vite production build completed.
- Required real Compose Playwright E2E: did not start. Docker failed to bind the E2E PostgreSQL published port: `Bind for 0.0.0.0:15433 failed: port is already allocated`.

## Environment cause and scope

The base verification database was published on host port `15433`. The verification shell also exported `INCIDENTLENS_E2E_DB_PORT=15433`, so `scripts/run-e2e.sh` attempted to publish its database to the already occupied port. The Compose projects had separate external networks (`incidentlens-ui-r4-net`, `10.241.0.0/24`; `incidentlens-e2e-net`, `10.241.1.0/24`) but the host port was not isolated. Therefore no Playwright assertions ran, and later `verify.sh` gates after `run-e2e.sh` were not reached. This is an infrastructure/configuration error, not evidence that the E2E criteria pass or fail.

No code in the candidate was changed. Per supervisor instruction, this SHA will not be rerun. A reviewer has separately identified a blocking P1; candidate approval is unavailable. No overall PASS or FAIL is asserted.
