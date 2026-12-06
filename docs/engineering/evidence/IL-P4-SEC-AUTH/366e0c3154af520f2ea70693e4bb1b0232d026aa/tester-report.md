# Independent tester report — IL-P4-SEC-AUTH

- Candidate: `366e0c3154af520f2ea70693e4bb1b0232d026aa`; expected parent `f69b5ec4daf036afef744faecdee807f6d9620d6`.
- Result: **FAIL / not approved for integration**, due reviewer-confirmed acceptance gap allowing illustrative production credentials through a finite placeholder denylist.
- Fresh detached tester worktree: `/tmp/incidentlens-p4-security-auth-tester-366e0c3154af520f`. Candidate source remained unchanged.
- Focused auth tests: 13 passed. PostgreSQL auth integration tests: 2 passed. Ruff, format and mypy passed.
- Full `verify.sh` was intentionally stopped after the independent review rejection. Partial log records Ruff, formatting, mypy and 106 unit tests passing before stop. Remaining gate is not claimed as passed.
- Scoped Compose cleanup succeeded; owned database, network and volume were removed.
- Raw outputs are in the accompanying log files; Compose-heavy logs are gzip-compressed byte-for-byte.
