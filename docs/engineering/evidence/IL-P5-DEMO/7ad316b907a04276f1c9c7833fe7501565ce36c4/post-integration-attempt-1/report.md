# Integrated full-gate report

**Result: BLOCKED.** The full verification command exited nonzero because the Grafana browser E2E process was killed at its nested timeout. The test produced no assertion result, so this run does not establish a product defect.

## Candidate and run

- Candidate SHA before and after: `7ad316b907a04276f1c9c7833fe7501565ce36c4`
- Worktree: `/tmp/incidentlens-integrated-full-gate-7ad316b9` (fresh detached checkout; clean after run)
- Command: `timeout --signal=TERM --kill-after=30s 1200s ./scripts/verify.sh` (invoked once)
- Start: `2026-12-05T21:39:35Z`; end: `2026-12-05T21:50:00Z`; elapsed: 625 seconds
- Exit code: 137
- Environment: `COMPOSE_PROJECT_NAME=il7dgate7-db`; `INCIDENTLENS_DB_PORT=55103` (dynamically allocated from an available loopback port); `INCIDENTLENS_E2E_PROJECT=il7dgate7` (9 characters)

## Stage results

| Stage | Result |
|---|---|
| Ruff format and lint | Pass |
| mypy | Pass (36 source files) |
| Backend unit tests | Pass (224 in 16.29s) |
| PostgreSQL integration tests | Pass (84 in 59.05s) |
| Frontend install, lint, tests, and build | Pass; gate advanced through these stages |
| Compose config and API/worker/frontend image builds | Pass; gate advanced through these stages |
| Main Playwright E2E | Pass (24/24; 1.3m) |
| Grafana role authorization integration tests | Pass (7 in 3.76s) |
| Grafana browser E2E | Blocked: `e2e/grafana.spec.ts` began (`[1/1]`) but did not produce a result |
| Demo scenarios, interactive demo origin, agent setup docs | Not run; verification stopped at Grafana E2E |

## Grafana interruption

`test-grafana-e2e.sh` line 129 reported that PID 359649, the nested command `timeout --signal=TERM --kill-after=10s 300s docker compose ... run ... e2e`, was `Killed`. Its configured browser-test deadline was 300 seconds with a 10-second kill-after. Docker events show the one-off E2E container ended at `2026-12-05T21:49:36Z` after 323 seconds with exit code 1; no Docker `oom` event was present. Its failure-time Compose snapshot showed the E2E run container still up for about five minutes, while API and Grafana were healthy. This indicates a browser E2E hang/timeout without a test assertion; it does not identify why the nested timeout process received SIGKILL.

The outer 1200-second deadline was not reached. Kernel OOM attribution was unavailable: `dmesg` access was denied and `journalctl -k` exposed no kernel entries. The available evidence does not establish resource exhaustion.

## Cleanup

- Removed only this run's `il7dgate7-db` containers and default network; cleanup exit code 0.
- Preserved the integration volume `il7dgate7-db_postgres_data`.
- Grafana and main Playwright scripts removed their own containers, networks, and volumes. No owned test resources remain except the preserved integration DB volume.
- Detached source worktree remains clean and at the requested SHA.

## Evidence

- `run-metadata.txt`
- `verify.log` (sanitized)
- `integration-cleanup.log`
- `grafana-container-event-summary.txt`
- `/tmp/incidentlens-grafana-e2e-failures/incidentlens-grafana-357587-1239/compose.log`
- `/tmp/incidentlens-grafana-e2e-failures/incidentlens-grafana-357587-1239/compose-ps.txt`
- `sanitization.txt`

A safe next step is a focused Grafana-spec diagnostic run in a fresh unique Compose project, with Playwright trace/step timeout diagnostics and process or cgroup memory monitoring. Do not restart the full gate until the cause is understood.
