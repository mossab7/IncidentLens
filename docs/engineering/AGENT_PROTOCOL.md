# Agent protocol

States: `PENDING → PLANNING → READY → IMPLEMENTING → TESTING → REVIEWING → VERIFYING → MERGING → COMPLETED`. Failures move to `FIXING`; unresolved external dependencies move to `BLOCKED`. `IMPLEMENTING` never transitions directly to `COMPLETED`.

Every assignment includes task ID, objective, scope, allowed files, acceptance criteria,
branch/worktree, base SHA, commands, and deliverables. Every report includes role, task ID,
status, modified files, commands and exit codes, evidence, findings, limits, and candidate SHA.
The supervisor validates report freshness against the candidate SHA and alone integrates.
