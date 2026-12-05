# IL-P3-CHAT exact-candidate verification

- Candidate: `fc2025d72868464f81feb1ed8e1937e835af5349`
- Parent: `220b1cfda13433695b3f0c771716cf97a76f4c76`
- Result: **PASS**
- Started: 2026-11-30 23:29:56 UTC
- Finished: 2026-11-30 23:31:39 UTC
- Full log: [`20261130T232956Z-verify.log`](20261130T232956Z-verify.log)
- Run metadata: [`20261130T232956Z-verify.meta`](20261130T232956Z-verify.meta)

Ran the requested `timeout 1200 ./scripts/verify.sh` at the exact candidate. It exited 0. Ruff formatting/check, mypy, 86 unit tests, 32 PostgreSQL integration tests, frozen frontend install, frontend lint/type checks/build, Compose config/build, two Playwright E2E journeys, and agent workflow documentation validation passed.

The integration suite includes `test_reclaimed_chat_claim_fences_stale_worker_finalization` (both parameterized orderings: old worker finishes after new completion, and while the new claim is active) and `test_chat_claim_fence_backfills_running_rows_and_downgrades`. Both passed as part of the 32 integration tests. The latter exercises real PostgreSQL upgrade from `0005_chat`, running-row backfill, and downgrade to `0005_chat`.

Compose was isolated using `/tmp/incidentlens-chat-compose-net.yaml`, verify project `incidentlens-chat-integration-verify` on `incidentlens-chat-integration-verify-net` (`10.252.0.0/24`), and E2E project `incidentlens-e2e` on `incidentlens-e2e-net` (`10.253.0.0/24`). No initial topology failure occurred, so no corrected rerun was needed. Compose printed its expected startup readiness `curl` retries and a warning that the pre-created networks were not Compose-created; services became healthy and all checks passed.

Removed the verify project's container and volume and both task-owned networks after the run. The E2E script removed its own project containers and volume. No unrelated networks or volumes were changed. `git diff --check` passed; rejected SHAs `467e3ba` and `bb1e8a1` are not ancestors of this candidate.
