# Independent review: ORCH-STATE-DB-MIGRATION

- Role: independent reviewer
- Candidate: `4f75ca43aebd9903700b2ec80e0406c4445b5c6b`
- Base: `7e6a6539d23ac904934f51031d12618c926bf5fb`
- Reviewed at: 2026-11-30 22:03:38 UTC
- Result: **REJECTED (CHANGES_REQUIRED)**
- Worktree: fresh detached worktree at `/tmp/incidentlens-orch-state-db-review-4f75ca43`

## Findings

### HIGH — stale import guard is outside the transaction

In `scripts/engineering_state.py:304-319` the code checks the current authority and source digest using a separate connection, then opens a second connection and starts `BEGIN IMMEDIATE` at line 323. Two import processes can both pass the preflight while the database is not yet authoritative (or while they read the same previous state). The second process then acquires the write lock after the first commits, sees a different digest at lines 324-327, and deletes/replaces every imported table without rechecking `authority='sqlite'`. A concurrent stale snapshot can therefore replace authoritative state and erase transitions/evidence/history, contrary to the stale-import protection contract. Recheck authority and digest under the same `BEGIN IMMEDIATE` transaction before any delete; reject a differing digest once SQLite is authoritative.

### MEDIUM — restore can partially overwrite sources when the second backup is corrupt

`restore_sources` (`scripts/engineering_state.py:109-118`) verifies a file and immediately replaces its destination before checking the next file. If `PROGRESS.md` is corrupt or absent, `tasks.json` has already been overwritten with the backup. This leaves a mixed source pair even though restore reports failure. Validate manifest shape and both files' checksums before replacing either destination.

### MEDIUM — evidence paths can escape the configured repository root

`_validate_evidence` (`scripts/engineering_state.py:240-267`) checks `(root / candidate).exists()` without resolving the path and proving it remains beneath `root`. A reference such as `docs/engineering/evidence/../../README.md` passes as evidence, and traversal can target existing paths outside the repository. Resolve and constrain evidence references to the repository root, and reject traversal/absolute paths.

## Validation and scope

- `git diff --check 7e6a6539d23ac904934f51031d12618c926bf5fb 4f75ca43aebd9903700b2ec80e0406c4445b5c6b` — passed.
- `uv run pytest tests/test_engineering_state.py -q` — passed, 6 tests.
- Inspected the full candidate diff, migration acceptance criteria, CLI defaults, ignore rules, storage schema, and import/export/restore/transition/validation paths.
- The reported non-integration test run (70 passed) and CLI lifecycle/rollback checks add useful evidence. Full test collection was blocked by the existing app import path/duplicate module issue; this limits broad regression confidence but is not the reason for rejection because the focused migration tests collected and passed. The correctness findings above are independently actionable and remain untested by the current suite.
- No implementation files were changed. This report is the only new file in this worktree.
