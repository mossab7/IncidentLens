# Independent lifecycle verification

**Status: PASS**
**Candidate:** `81be328b383463f3213473a8b3aa5d9938699764`
**Tester worktree:** detached at the exact candidate SHA; no source files changed.

## Acceptance results

| Criterion | Result | Evidence |
| --- | --- | --- |
| Scratch directory removed on EXIT | PASS | Runner reported cleanup success; zero `.grafana-e2e.*` scratch directories remained. |
| Images built before app service health/startup | PASS | Combined run log shows all four images built before the script's app-service `up --wait`; container events show API/frontend/worker startup and API healthy afterward. |
| Unique Compose project, isolated networks, dynamic loopback ports | PASS | The runner generated a unique project and its successful network/port guards validated project labels, distinct private subnets, and dynamically allocated loopback ports. Project names and endpoints are redacted from persisted output. |
| Services ready before E2E requests | PASS | Before the first E2E container start, events show `db`, `grafana`, and `api` healthy and `frontend` and `worker` started. |
| `compose run --no-deps` preserves API lifecycle | PASS | Project events show one API create/start and no subsequent API create/start/restart after readiness or during the E2E run. The later API stop is the script's explicit outage-state step. |
| Real PostgreSQL role authorization | PASS | 7 integration tests passed. |
| Three Grafana Playwright specs | PASS | `grafana.spec.ts`, `grafana-states.spec.ts`, and `grafana-outage.spec.ts` each passed. |
| Signal, repeated-signal, timeout, and error/status cleanup behavior | PASS | All 17 cleanup lifecycle tests passed, covering SIGINT/SIGTERM, repeated signals, timeout failures, teardown status, residual-resource checks, and primary-error precedence. |
| Project cleanup and global inventory | PASS | Zero project-labeled containers, networks, and volumes remained; global counts were unchanged at 36 containers, 6 networks, and 155 volumes. |
| Bounded commands | PASS | Cleanup tests were bounded at 300s and the real gate at 900s; the real gate completed in 63s. |

## Commands and outcomes

| UTC start–end | Exit | Exact command |
| --- | ---: | --- |
| 2026-12-04T21:19:26Z – 2026-12-04T21:19:26Z | 0 | `bash -n scripts/test-grafana-e2e.sh` |
| 2026-12-04T21:19:35Z – 2026-12-04T21:19:49Z | 0 | `timeout --signal=TERM --kill-after=10s 300s uv run pytest tests/test_grafana_e2e_runner_cleanup.py -q` |
| 2026-12-04T21:19:26Z – 2026-12-04T21:19:26Z | 0 | `git diff --check 5f2cdbc378907bbe42ce084a9b758514bc0a448d..81be328b383463f3213473a8b3aa5d9938699764` |
| 2026-12-04T21:19:26Z – 2026-12-04T21:19:26Z | 0 | `uv run ruff check tests/test_grafana_e2e_runner_cleanup.py` |
| 2026-12-04T21:19:26Z – 2026-12-04T21:19:26Z | 0 | `uv run ruff format --check tests/test_grafana_e2e_runner_cleanup.py` |
| 2026-12-04T21:23:19+00:00 – 2026-12-04T21:24:22+00:00 | 0 | `timeout --signal=TERM --kill-after=30s 900s ./scripts/test-grafana-e2e.sh` |

The real Compose log is persisted in sanitized form at `grafana_e2e_sanitized.log`. Container events are persisted with only timestamp, normalized action, and service fields at `docker_events_sanitized.log`; raw event IDs, project names, credentials, and endpoints were not retained. Inventory evidence contains counts only.

Quick-check logs and per-command metadata are in this directory. The final candidate diff check, shell syntax check, Ruff checks, cleanup pytest output, and real E2E output all exited zero.
