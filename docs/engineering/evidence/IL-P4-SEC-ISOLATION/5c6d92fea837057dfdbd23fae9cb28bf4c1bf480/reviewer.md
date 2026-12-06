# Independent review — IL-P4-SEC-ISOLATION

- Exact candidate: `5c6d92fea837057dfdbd23fae9cb28bf4c1bf480`
- Exact base: `1fe4348fa8f438b6a1a5e964fcd27490293f0e39`
- Candidate parent: exact requested base
- Result: **APPROVED** for the workspace-isolation implementation and acceptance criteria
- Review type: fresh detached worktree, read-only source/test review; no tests executed by reviewer

## Findings

No blocking correctness, workspace-isolation, migration, or test-weakening findings in the candidate diff.

## Review details

The migration adds a unique `(incidents.id, incidents.workspace_id)` target and replaces the incident-only references from investigations, alert receipts, and incident events with composite references. Workspace IDs remain separately constrained to `workspaces`. Constraint names, upgrade order, and downgrade order are coherent: old FKs are restored before the unique target constraint is removed. Existing mismatched legacy rows cause the migration to fail instead of being rewritten or discarded. This preserves fail-closed behavior; operators should be aware that such rows would require explicit remediation before upgrade.

The migration lifecycle assertions now require the `0007_incident_workspace` head, the unique incident key, and the three composite FK definitions. Lifecycle coverage exercises empty database to head, valid data at head, downgrade to base, the legacy `0001_initial` data path through head including alert receipt source-key backfill, a second downgrade, and re-upgrade. The test also checks the expected pgvector extension and schema constraints.

Cross-workspace tests cover HTTP incident, investigation, event, chat, cited-evidence, knowledge, and Grafana paths. The added real TCP/Uvicorn SSE test creates a private marker in an investigation event, confirms the owner stream receives the event, and confirms a foreign workspace receives 404 without the marker. The chat streaming test verifies a real citation ID is present in the authorized completed event, the owner can read the cited evidence, and a foreign workspace cannot read the stream or cited evidence and receives no citation/private marker in the response.

The new workspace-selection regression sends `X-Workspace-Slug`, `X-Workspace-ID`, and a body `workspace_id` inconsistent with the bearer token, then verifies the persisted incident remains in the token's workspace and is inaccessible from the other workspace. The webhook regression supplies conflicting root and alert-label workspace fields and verifies the incident is stored only in the workspace mapped to its webhook token.

`test_worker_fails_workspace_mismatched_investigation` was changed to assert that PostgreSQL rejects the invalid row at insert time. This is not a weakened check: the model and migration now make such a row unpersistable, and the new database regression independently rejects mismatched rows for investigations, alert receipts, and incident events while confirming valid same-workspace rows remain insertable.

## Separate observed issue

The parent reported an earlier intermittent failure in the pre-existing chat cancellation test: cancellation can escape during `AsyncSession` setup after the turn is marked `running`; a later focused suite passed with no related source/test change. This code path is outside this candidate's diff and is tracked separately as `IL-P3-CHAT-CANCEL-RACE`. It does not change this review result, but the candidate's integration still requires the independent tester's complete verification gate to pass.

## Hygiene

The reviewed diff is limited to the migration, ORM model constraints, and integration tests. `git diff --check BASE CANDIDATE` passed. No generated artifacts, credentials, or unrelated source changes were present. This report is saved in this detached review worktree and was not committed.
