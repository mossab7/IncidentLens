# Independent tester report: IL-P3-CHAT-LEASE-FENCING

- Candidate: `4f80e767ae7358a15ee2b121c7836086b8dd64bb`
- Worktree: `/tmp/incidentlens-p3-chat-fencing-clean`
- Result: **PASS.** The full verification script passed after giving the integration database and E2E stack separate project-specific external bridges. An earlier full-gate attempt on a shared bridge failed from duplicate `db` DNS aliases; standalone E2E passed on an isolated bridge before the corrected full run.
- Candidate ancestry: `git merge-base --is-ancestor 467e3ba HEAD` exit 1; `git merge-base --is-ancestor bb1e8a1 HEAD` exit 1.
- Candidate source was not edited. Only this evidence directory was added.

## Acceptance evidence

- `tests/integration/test_chat_http.py::test_reclaimed_chat_claim_fences_stale_worker_finalization` is parametrized over both barrier schedules: A finalizes after B has completed, and A finalizes after B has reclaimed but before B completes. Both assert rotated generation/token; the latter checks that stale A emits no delta or terminal event and changes no turn state before B completes. Both finish with exactly B's answer/events and one terminal event.
- `backend/app/chat_service.py` claims under row lock, increments generation and rotates token before committing the claim. Finalization conditionally updates by turn ID, workspace ID, running status, and token. A failed conditional update returns before adding events. The successful final update and all answer/delta/terminal events share one transaction.
- Citation validation is completed before publication. Invalid citations are covered by `test_invalid_citation_is_never_exposed_over_http_or_replay`.
- `test_chat_claim_fence_backfills_running_rows_and_downgrades` covers migration 0005→0006 running-row backfill and downgrade.
- Existing HTTP chat integration coverage includes replay, workspace isolation, idempotency, limits, worker restart/expired-lease recovery, and cancellation/failure persistence.

## Commands and results

- `COMPOSE_PROJECT_NAME=incidentlens-chat-fence-focused INCIDENTLENS_DB_PORT=15543 make test-integration` — exit 2 before tests; Docker default bridge IPAM pool exhausted (`all predefined address pools have been fully subnetted`). Log: `focused-integration.log`.
- `COMPOSE_FILE=compose.yaml:/tmp/il-chat-fence-network.yaml COMPOSE_PROJECT_NAME=incidentlens-chat-fence-focused INCIDENTLENS_DB_PORT=15543 make test-integration` — **exit 0, 32 passed**. Dedicated bridge subnet: `10.254.0.0/24`. Log: `focused-integration-custom-subnet.log`.
- `PYTHONPATH=backend uv run pytest tests -q --ignore=tests/integration` — **exit 0, 86 passed**. Log: `backend-unit.log`.
- `uv run ruff format --check backend tests` — **exit 0**. Log: `ruff-format.log`.
- `uv run ruff check backend tests` — **exit 0**. Log: `ruff-check.log`.
- `PYTHONPATH=backend uv run mypy backend/app` — **exit 0**. Log: `mypy.log`.
- `COMPOSE_FILE=compose.yaml:/tmp/il-chat-fence-e2e-network.yaml INCIDENTLENS_E2E_DB_PORT=15544 INCIDENTLENS_E2E_API_PORT=18044 INCIDENTLENS_E2E_FRONTEND_PORT=15174 ./scripts/run-e2e.sh` — **exit 0, 2 Playwright tests passed** on isolated bridge `10.253.0.0/24`. Log: `compose-playwright-isolated.log`.
- `timeout 1200 ./scripts/verify.sh` with dedicated bridge and ports — exit 1 on Playwright E2E after backend checks passed (Ruff, mypy, 86 unit, 32 PostgreSQL integration, frontend install/lint/type/build, Compose builds). The API reported `InvalidRequestError: Could not refresh instance '<Incident ...>'`; UI did not see the incident. Log: `full-verify.log`.
- The full-gate retry also exited 1 at E2E; stopping the verify DB after E2E containers had started did not prevent the already-resolved duplicate DNS alias. Backend/frontend checks repeated successfully. Log: `full-verify-isolated-db.log`.
- `timeout 1200 ./scripts/verify.sh` with `/tmp/chatfence-by-project.yaml` mapping each Compose project to its own external bridge — **exit 0**. Integration DB used `incidentlens-chat-fence-verify-net` (`10.254.0.0/24`), while E2E DB used `incidentlens-e2e-net` (`10.253.0.0/24`). This passed Ruff, mypy, 86 unit tests, 32 real PostgreSQL integration tests, frontend install/lint/type/build, Compose builds, both Playwright journeys, and the agent workflow document check. Log: `full-verify-project-isolated-networks.log`.

The initial integrated E2E failures were caused by shared-network DNS alias interference. The project-specific network rerun removed that interference and the full gate passed.

## Teardown

Removed only task-owned Compose containers, PostgreSQL volumes, and temporary Docker networks. The two pre-existing PostgreSQL containers were left running. Worktree source remains unchanged; evidence is the only untracked path.
