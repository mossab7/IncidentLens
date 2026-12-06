# ORCH-STATE-SNAPSHOT-RECOVERY independent test report

- Role: independent tester
- Result: **FAIL**
- Candidate: `93cce9e5b76797308dbafc783ac9e9692d5eabf0`
- Parent: `5316b7c31d5b8ff202efbc0fe7a7115ad0b8ba00` (verified exact)
- Rejected `29f14f8` ancestry: absent (`git merge-base --is-ancestor 29f14f8 HEAD` returned 1)
- Test checkout: fresh detached worktree at `/tmp/incidentlens-orch-state-lock-tester-93cce9e`

## Checks

All requested ordinary checks passed:

- `uv run pytest -q tests/test_engineering_state.py` — exit 0, **11 passed**.
- `uv run ruff check scripts/engineering_state.py tests/test_engineering_state.py` — exit 0.
- `uv run ruff format --check scripts/engineering_state.py tests/test_engineering_state.py` — exit 0, both files formatted.
- `git diff --check HEAD` — exit 0.

These tests exercise process lock contention (restore is rejected while a separate process imports), stale snapshot rejection, source mutation during backup and rollback, transaction rollback on invalid input, import/export restart regeneration, restore, and checksum corruption rejection.

## Acceptance failure: non-cooperating writer race

I ran `noncooperating_writer_probe.py`, which intercepts the SQLite `COMMIT` call and directly edits `tasks.json` immediately before forwarding that commit. This models a writer that does not use the shared lock. Output:

```text
DIRECT_WRITE: source changed after final signature check, before SQLite COMMIT
IMPORT_RESULT: succeeded
SOURCE_CHANGED: True
DB_DIGEST_MATCHES_PREWRITE_SNAPSHOT: True
DB_AUTHORITY: sqlite; imported_task_count=1
```

Therefore import can switch authority successfully while the source files no longer match the stored source digest. The final `_assert_sources_unchanged` check happens before `con.execute("COMMIT")`; the process lock only excludes cooperating operations. The candidate does **not** fail closed for the stated direct-writer window, so acceptance fails despite passing its focused suite and Ruff checks.

## Evidence files

- `noncooperating_writer_probe.py` — deterministic direct-writer probe.
- `tester-report.md` — findings and results.
