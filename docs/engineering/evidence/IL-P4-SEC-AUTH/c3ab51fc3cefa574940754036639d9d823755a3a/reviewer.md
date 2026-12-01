# Independent review: IL-P4-SEC-AUTH

Candidate: `c3ab51fc3cefa574940754036639d9d823755a3a`
Expected parent: `f69b5ec4daf036afef744faecdee807f6d9620d6`
Review type: exact-SHA, read-only source review plus focused verification

## Result

**Approve the credential hardening implementation, with integration verification pending.** No source-level blocker was found in the reviewed authentication/configuration slice. The real-PostgreSQL HTTP tests could not run because `TEST_DATABASE_URL` was not configured in the review environment.

This approval is limited to child task `IL-P4-SEC-AUTH`. It does not satisfy parent `IL-P4-SECURITY`, whose additional workspace isolation, request/resource limits, shared rate limits, SSRF/provider/prompt-injection regressions, and integrated verification remain separate acceptance criteria.

## Provenance

- Candidate parent is exactly `f69b5ec4daf036afef744faecdee807f6d9620d6`.
- Neither rejected SHA `366e0c3154af520f2ea70693e4bb1b0232d026aa` nor `8514506ad943939e09a43e37c590ce7148ebbc0a` is an ancestor of the candidate (`git merge-base --is-ancestor` returned false for both).
- Reviewed the commit diff and ran commands in a detached worktree at the candidate SHA. The supervisor checkout had unrelated dirty changes; they were not used or modified for the review.

## Findings

- Production mode rejects an empty or malformed credential map, invalid/duplicate tokens, invalid workspace slugs, any nonempty development user-token map, and overlap between user and Alertmanager token values. API lifespan validates this before serving requests. Production user and webhook lookups use separate maps; development lookups retain the configured local defaults.
- Production token syntax is exactly 64 lowercase hex characters. `secrets.token_hex(32)` values satisfy the syntax. The low-entropy filter rejects fewer than 12 distinct characters, runs of 10 or more identical characters, period 1–32 with at least 90% repeated comparisons, and a hex step repeated at least 60 times. This covers the requested prose examples (through the hex-format check), repeated blocks, near-periodic strings, long runs, and monotonic sequences. A random 64-character hex credential has a very small false-positive risk from the distinct-character threshold (calculated occupancy probability about `1.65e-7`); other thresholds are more selective. This filter is a heuristic and cannot establish that a value was generated cryptographically, but the documented `secrets.token_hex(32)` generator is accepted.
- Settings hold credential maps as `SecretStr`; validation errors are generic and do not include credential material. Tests check `repr(settings)` and errors for leakage.
- Bearer auth rejects missing, non-Bearer, and unknown credentials with 401. The integration test supplies a forged workspace header and body field and verifies lookup remains bound to the token's workspace. The webhook test supplies conflicting workspace-like payload fields and checks token mapping selects the destination workspace.
- Workspace map values are validated as slugs (lowercase alphanumeric components separated by single hyphens, up to 80 characters). Existing auth behavior provisions a workspace when an authenticated token maps to a slug not already in the database; if “mapped to valid workspaces” is intended to require a pre-provisioned workspace registry, that stronger requirement is not enforced by this candidate.
- Compose defaults to development mode with the legacy local user and webhook maps; production mode requires explicit map overrides and an empty development map, consistent with the new security documentation. No generated or credential files were added in the candidate diff.

## Verification

- `PYTHONPATH=backend uv run pytest tests/test_auth_security.py -q` — **18 passed**.
- `PYTHONPATH=backend uv run pytest tests/integration/test_auth_security.py -q` — **2 errors at fixture setup** because `TEST_DATABASE_URL` is unset; the fixture explicitly requires real PostgreSQL.
- Running both files in one pytest invocation also hits an import-file mismatch because both modules have the same basename. Separate invocation avoids that collection issue.
- `git diff f69b5ec4daf036afef744faecdee807f6d9620d6 c3ab51fc3cefa574940754036639d9d823755a3a --check` — clean.
