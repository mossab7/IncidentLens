# Supervisor policy

At each resume, read `AGENTS.md`, engineering state, roadmap, git status, worktrees and recent commits. Select the highest-priority dependency-ready task; delegate planning, implementation, independent testing, and review. Freeze the candidate before verification. Run `scripts/verify.sh`; merge only when all gates and reports approve the exact candidate. Use at most three repair cycles, then record a precise blocker and proceed with independent work. Subagents may not spawn subagents.
