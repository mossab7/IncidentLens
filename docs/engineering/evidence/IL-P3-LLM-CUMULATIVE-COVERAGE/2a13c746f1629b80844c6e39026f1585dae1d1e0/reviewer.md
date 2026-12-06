# Independent review: cumulative investigation deadline and partial tool accounting

- Task: IL-P3-LLM-CUMULATIVE-COVERAGE
- Role: independent reviewer
- Candidate: `2a13c746f1629b80844c6e39026f1585dae1d1e0`
- Reviewed: 2026-11-30 (UTC)
- Result: APPROVED

## Acceptance criteria reviewed

- A single configured wall-clock timeout includes configured model decisions and tool execution across multiple rounds.
- If a later model decision times out after a tool completes, the persisted state remains failed with `completed_at`, no finding/completed event, exactly one failure event, and truthful persisted tool/evidence counts.
- Failure-path tool count is derived only from evidence rows belonging to both the investigation and its workspace.

## Review

Verified `HEAD` is exactly `2a13c746f1629b80844c6e39026f1585dae1d1e0`. The production change counts `Evidence` rows constrained by `investigation_id` and `workspace_id` in the worker exception path. The count query runs before the existing commit, so evidence and the failure event from a completed first tool round are committed together with failed status and `completed_at`. A timeout in a later decision does not produce the normal finding/completed writes.

The new integration test uses the real worker and PostgreSQL. It supplies a valid `query_metrics` request on the first provider round, delays both the first decision and tool execution below the full deadline, then blocks the second decision until cancellation. It checks two decision calls, cancellation, bounded overall elapsed time, one persisted evidence row and evidence event, `tool_calls == 1`, failed state, `completed_at`, no finding/completed event, and exactly one failed event. The event synchronization makes the round transition deterministic; the wall-clock budget has a two-second outer test margin.

No correctness, security, race, or maintainability issue found in the changed code. The query is scoped to both identifiers and is only used for the already claimed investigation under the worker's transaction. `git diff --check HEAD^ HEAD` passed. I did not rerun the full gate; the independent tester is assigned that verification separately.

## Verification evidence

- `git rev-parse HEAD` — `2a13c746f1629b80844c6e39026f1585dae1d1e0`.
- `git diff --check HEAD^ HEAD` — exit 0.
- Reviewed commit diff for `backend/app/worker.py` and `tests/integration/test_worker.py` at the exact SHA.
- Full gate result remains pending from the independent tester.

## Scope limits

This approval covers the partial tool-count correction and cumulative deadline regression test on this exact SHA. The full verification gate and integration approval remain required before merge.
