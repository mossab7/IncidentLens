# Independent tester report — IL-P4-SEC-AUTH

- Candidate: `8514506ad943939e09a43e37c590ce7148ebbc0a`; exact base `f69b5ec4daf036afef744faecdee807f6d9620d6`; fresh detached worktree and clean source verified.
- Result: **FAIL / not approved** because reviewer reproduced the patterned token `0123456789abcdef` repeated four times, accepted by the candidate's 64-hex/12-distinct-char rule.
- Focused auth unit tests: 13 passed. Real PostgreSQL integration tests: 10 passed on isolated test DB. Ruff check, format, and mypy passed.
- Full `timeout 1200 ./scripts/verify.sh`: **NOT RUN** following reviewer rejection; no full-gate claim.
- Compose resources were scoped and cleaned; no task containers remained.
- Command logs are retained here; `.log.gz` files preserve raw output byte-for-byte.
