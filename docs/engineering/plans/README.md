# Delegated plans

Architecture agents place bounded, dependency-aware task plans here. Each plan names the
base SHA, acceptance criteria, risks, validation commands, and worktree boundary. A plan is
advisory until the supervisor records a task assignment in `../state/tasks.json`.
