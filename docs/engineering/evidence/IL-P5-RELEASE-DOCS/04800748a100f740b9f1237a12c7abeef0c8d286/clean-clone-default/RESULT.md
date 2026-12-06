# Clean-clone deployment result

**Result: PASS for documented local setup and real-stack demo.**

- Tested exact documentation candidate: `04800748a100f740b9f1237a12c7abeef0c8d286`.
- Clone: `/tmp/incidentlens-p5-release-docs-clean-default-048`; detached HEAD matched the candidate and tracked working tree was clean before and after.
- This candidate differs from accepted product code SHA `7ad316b907a04276f1c9c7833fe7501565ce36c4` only by README/docs/evidence files; executable product files are unchanged.
- The run used README's default `.incidentlens-demo` state directory, generated ports, loopback frontend/API URLs, and the default project-scoped Compose network. No host environment overrides, pre-existing local config, or database state were used.

## Commands and results

| Command/check | Result |
| --- | --- |
| `docker compose version` | exit 0; see `preflight.log` |
| `python3 --version` | exit 0; Python 3.11.2 |
| `flock --version` | exit 0; see `preflight.log` |
| `git checkout --detach 04800748a100f740b9f1237a12c7abeef0c8d286` | exit 0; exact candidate SHA |
| `scripts/demo.sh up` | exit 0; built the stack, migrations/readiness completed, printed a dynamically allocated loopback frontend URL |
| `scripts/demo.sh list` | exit 0 |
| `scripts/demo.sh scenario checkout-5xx` | exit 0; real Alertmanager/API flow created an incident |
| `GET /healthz`, `GET /readyz`, frontend `/` | HTTP 200 for all three |
| `scripts/demo.sh test` | exit 0; Playwright passed the seven-scenario real API/UI/investigation/SSE journey, telemetry-outage browser journey, and model-outage browser journey |
| `scripts/demo.sh down` | exit 0; removed only this run's project and volumes |
| owned containers/networks after cleanup | 0 containers and 0 networks for both interactive and E2E Compose project labels |
| tracked clean-clone status after cleanup | clean |

Detailed outputs, timestamps, and exit codes are in this directory's `*.log`, `*.log.gz`, `*.meta`, and `run-metadata.txt` files. Five captured Docker logs are delivered as deterministic gzip copies and decompress byte-for-byte to the originals; the uncompressed originals remain on candidate `01cf0fe4386b4b1c1c6b03ba2147892a8bb60dfe` with hashes in the canonical state evidence. The independent tester report uses explicit `<br>` formatting in this delivery tree; its original file remains on that candidate, and its outcome text is unchanged. The run used local Prometheus/Loki/PostgreSQL and the deterministic decision provider. It does not establish external LLM behavior, production deployment readiness, or production quality.

An initial supervisor wrapper invocation of `list` exited 2 because the wrapper passed the clone path as the command argument. The logged invocation was corrected without changing the repository; the documented `scripts/demo.sh list` command then exited 0. This was a test-harness invocation error, not an application failure. No repair budget was consumed.
