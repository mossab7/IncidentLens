# IL-P4-GRAFANA-SIGNAL-BOUNDARY-RECOVERY exact-SHA test evidence

- Tested detached HEAD: `81be328b383463f3213473a8b3aa5d9938699764`.
- Base SHA for diff check: `33bd981ac9b78d0a77d8c5930c383ede0db6b4e8`.
- Final repair delta parent SHA: `feb2493afb8074efe27b028539b063de41411072`.
- Worktree: `/tmp/incidentlens-p4-grafana-signal-boundary-tester-81be328b383463f3213473a8b3aa5d9938699764` (detached HEAD; source/tests not modified).
- All times below are UTC on 2026-12-04.

## Exact command results

| Start (UTC) | Command | Exit | Result |
|---|---|---:|---|
| 21:10:22 | `git diff --check 33bd981ac9b78d0a77d8c5930c383ede0db6b4e8..81be328b383463f3213473a8b3aa5d9938699764` | 0 | Clean |
| 21:10:27 | `bash -n scripts/test-grafana-e2e.sh` | 0 | Syntax valid |
| 21:10:30 | `uv run ruff check tests/test_grafana_e2e_runner_cleanup.py` | 0 | All checks passed |
| 21:10:34 | `uv run ruff format --check tests/test_grafana_e2e_runner_cleanup.py` | 0 | Already formatted |
| 21:10:38 | `timeout --signal=TERM --kill-after=10s 300s uv run pytest tests/test_grafana_e2e_runner_cleanup.py -q` | 0 | 17 passed in 13.61s |
| 21:11:25–21:12:28 | `timeout --signal=TERM --kill-after=30s 900s ./scripts/test-grafana-e2e.sh` | 0 | Single run; completed successfully |

The cleanup unit suite covers bounded `ps` polling and confirms a missing process is accepted only after `os.kill(pid, 0)` returns ESRCH; permission or other observation failures fail the test. It verifies `up-exit < timeout-completed < signal-injected < down-start`, one teardown, 130/143 signal statuses, repeated signals during down and each inventory query, preservation of primary failure status when teardown fails, inventory timeout and residual-resource failures, and successful cleanup. All 17 tests passed.

The one real Compose run passed the PostgreSQL role authorization integration suite (7 passed) and all three Grafana Playwright specs (discovery, live state bounds, and datasource outage; each 1 passed). It ended with the script's project-scoped empty containers/networks/volumes verification. The runner generated a unique randomized Compose project name; its name, ports, and any resource identifiers are redacted in the attached log.

## Global Docker inventory comparison

Read-only snapshots were taken immediately before and after the real Compose run using `docker ps -aq`, `docker network ls -q`, and `docker volume ls -q`. The evidence stores SHA-256 digests of sorted inventories and SHA-256 digests of the counts; it does not store raw IDs or raw counts.

| Resource kind | Count SHA-256 (before = after) | Inventory SHA-256 (before = after) | Comparison |
|---|---|---|---|
| Containers | `76a50887d8f1c2e9301755428990ad81479ee21c25b43215cf524541e0503269` | `ee385c4c066f80eb24126434a2a2c0bd6cc91a85d41eb79a4525bf977361ce3c` | unchanged |
| Networks | `e7f6c011776e8db7cd330b54174fd76f7d0216b612387a5ffcfb81e6f0919683` | `2621b0579822075fa8828d18bf0edf95cb9004efd3215b9473651271b468eb91` | unchanged |
| Volumes | `210e3b160c355818509425b9d9e9fd3ea2e287f2c43a13e5be8817140db0b9e6` | `b4625f9045130d268098a404d9e3e30a8c0ca67e7a3cf7246deef81fb143f373` | unchanged |

No quota/config changes or resource pruning were performed. The only generated local environment artifact was the ignored `.venv` created by `uv run` for the required checks.

## Verdict

**PASS** — every required exact-SHA command passed, the single real Compose run passed, the project-scoped inventory was empty after teardown, and the sanitized global inventory hashes matched before and after.

Attached log: [`grafana-e2e.sanitized.log`](./grafana-e2e.sanitized.log).
