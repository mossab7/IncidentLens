# Independent exact-SHA review

Candidate `42998f5e7544b8d58dd7ebd5fd874a51df4acb5d`: **APPROVED**.

Reviewer verified exact SHA, clean base `5316b7c31d5b8ff202efbc0fe7a7115ad0b8ba00`, no ancestry from rejected `a5b5beb`, clean worktree/diff, and 31 focused tests. `_run_git` is the sole Git subprocess boundary and converts `TimeoutExpired` to `StateError`; all SHA/ref operations use it. Candidate-history validation and progress SHA normalization complete before backup creation/DB connection, and import performs no Git subprocess after backup. Validation recursively checks case-insensitive `sha`, semantic `base`, `*_sha`, and `*_commit` keys as full 40-hex commit objects via `cat-file -t`; valid progress short SHAs resolve once to full IDs before import. Tests cover malformed/missing/nonexistent/blob/tree/nested SHA fields, progress normalization, Git timeout side effects, and no post-backup Git calls. No findings.
