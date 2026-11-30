# Independent review: ORCH-STATE-DB-MIGRATION

- **Candidate:** `cff325b9c62c3c8f88c9a88cca910710b4e8f071`
- **Base:** `5316b7c31d5b8ff202efbc0fe7a7115ad0b8ba00`
- **Review worktree:** `/tmp/incidentlens-orch-state-db-review-cff325b`
- **Reviewed:** 2026-11-30 22:28:11 UTC
- **Status:** **REJECTED**

## Findings

### MEDIUM — backup bytes can differ from the imported source snapshot

[`scripts/engineering_state.py:319`](/tmp/incidentlens-orch-state-db-review-cff325b/scripts/engineering_state.py:319) reads both source files and computes the digest used for the SQLite authority record. After validation, [`scripts/engineering_state.py:328`](/tmp/incidentlens-orch-state-db-review-cff325b/scripts/engineering_state.py:328) calls `backup_sources`, which reopens and rereads both paths at lines 68–85. If either source changes between these reads, SQLite imports and records the first byte snapshot while the manifest checksums and restore files describe the second. The database can then claim an authoritative source digest whose matching backup is unavailable, undermining recovery provenance. Pass the already-read bytes into backup creation (or verify the copied hashes against the captured digest before committing) so the manifest and imported source are the same snapshot.

### MEDIUM — task candidate history is not Git-validated

[`validate_document`](/tmp/incidentlens-orch-state-db-review-cff325b/scripts/engineering_state.py:294) validates `base_commit`, `candidate_commit`, `rejected_candidates`, and progress candidate SHAs, but does not inspect a task's existing `candidate_history` entries. The importer preserves those entries in the task payload, so a nonexistent or malformed SHA in that field can be accepted and exported as historical candidate evidence. Validate each candidate-history SHA and its disposition before authority switches (or derive the history only from already-validated sources).

## Reviewed requirements / limits

- Import parses and validates before database mutation, then serializes authority checks and replacement under `BEGIN IMMEDIATE`; failed imports roll back.
- The stale-source digest check is inside that transaction. Concurrent imports of different snapshots therefore cannot both replace state after the authority switch.
- Evidence validation now rejects POSIX and Windows absolute paths with evidence suffixes before relative extraction, and resolves relative references to reject traversal and symlink escapes. URL text is stripped before filesystem-path extraction.
- Restore verifies both manifest checksums before replacing either destination. Per-file exports use temporary files, fsync, and atomic replace; rerunning export regenerates snapshots from SQLite.
- The code documents and ignores the default SQLite database and sidecars. Transition state and history writes use one transaction.
- I did not run tests, consistent with the reviewer assignment; the independent tester reports focused 9, 73 unit tests, Ruff/format, CLI lifecycle, and byte-restore PASS. `git diff --check` passed in this review worktree.

## Commands and diff reviewed

- `git status --short --branch` — clean detached worktree at the candidate.
- `git merge-base --is-ancestor 4f75ca43 cff325b9c62c3c8f88c9a88cca910710b4e8f071` — exit 1; rejected SHA is not an ancestor.
- `git merge-base --is-ancestor c9ecee7 cff325b9c62c3c8f88c9a88cca910710b4e8f071` — exit 1; rejected SHA is not an ancestor.
- `git diff 5316b7c31d5b8ff202efbc0fe7a7115ad0b8ba00...HEAD -- scripts/engineering_state.py tests/test_engineering_state.py` — reviewed the 20-line candidate delta, including POSIX/Windows absolute-path rejection, Windows relative normalization, and URL exclusion.
- Inspected the inherited import/export implementation and schema at the candidate SHA for the source digest, backup, history, transaction, CLI, and evidence requirements.
- `nl -ba scripts/engineering_state.py | sed -n '120,500p'`
- `nl -ba scripts/engineering_state.py | sed -n '497,680p'`
- `git diff --check 5316b7c31d5b8ff202efbc0fe7a7115ad0b8ba00...HEAD` — exit 0.

The candidate was not modified; this report is the only worktree addition.
