# Candidate history validation probes

Candidate: `42998f5e7544b8d58dd7ebd5fd874a51df4acb5d`

The saved `validation.log` reruns `tests/test_engineering_state.py` against this checkout and records its exact HEAD and diff check. The suite's candidate-history cases verify:

- Full commits are accepted for history `sha`, `source_approved_sha`, and nested `review.reviewed_sha` when each identifies a commit in the selected repository.
- Progress abbreviations resolve to full commit SHAs.
- History entries missing `sha`, malformed/abbreviated IDs, unresolved IDs, blobs, trees, and nested commit fields with invalid IDs are rejected. A non-object history entry and invalid history shape are also rejected.
- Invalid `sha`, `base`, `source_approved_sha`, `integration_commit`, and task `candidate_commit` imports leave the task source bytes unchanged, create no backup, and preserve SQLite authority, source digest, and task payload.
- Timeouts from `_git_object`, `_git_commit_object`, and `_resolve_commit_sha` become `StateError`. Timeout during candidate-history or progress resolution leaves source bytes, backup listing, SQLite source digest, and task payload unchanged.
- The post-backup guard raises if any Git subprocess call occurs after backup creation. Successful normalized progress import records exactly `rev-parse` followed by `cat-file`; the stored history and candidates table contain the resolved full SHA.

Test context is pytest's fresh per-test `tmp_path`, including isolated temporary Git repositories, SQLite databases, and backup directories. The candidate checkout itself is unchanged except for this evidence directory.
