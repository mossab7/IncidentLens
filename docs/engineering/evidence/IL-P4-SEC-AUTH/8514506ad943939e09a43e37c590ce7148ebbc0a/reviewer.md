# Independent review: 8514506ad943939e09a43e37c590ce7148ebbc0a

Parent reviewed: `f69b5ec4daf036afef744faecdee807f6d9620d6`
Review scope: security/auth candidate diff and stated acceptance criteria. Read-only review.

## Verdict

**Changes requested.** The production credential validator checks shape and character diversity, but its low-entropy check is insufficient. This leaves the explicit requirement to reject low-entropy credentials unmet.

## Finding

- **High: repeated/structured values pass the purported strength check.** In `backend/app/config.py`, `_validated_token_map` accepts any 64-character lowercase hex token with at least 12 distinct characters (`len(set(token)) < 12`). For example, `0123456789abcdef` repeated four times passes. This value has a predictable 16-character pattern and is not a 256-bit generated secret. The test cases reject a uniform repeated character but do not cover repeated blocks or other structured low-entropy values. Replace the diversity heuristic with a robust generation/validation contract, and test repeated-block examples.

## Checks

- Candidate is exactly `8514506ad943939e09a43e37c590ce7148ebbc0a`; isolated worktree was clean at checkout.
- `git merge-base --is-ancestor 366e0c3 8514506ad943939e09a43e37c590ce7148ebbc0a`: false (exit 1).
- `PYTHONPATH=backend uv run pytest tests/test_auth_security.py -q`: **13 passed**.
- Integration test collection was attempted separately; both tests stopped at fixture setup because `TEST_DATABASE_URL` is not configured. The fixture requires PostgreSQL via asyncpg.
- Combined invocation of the two paths is not supported because both test modules share the basename `test_auth_security.py` (pytest import mismatch); separate invocations were then used.

## Reviewed criteria

- Illustrative prose tokens and uniform low-diversity tokens are rejected. **Partial:** structured repeated patterns still pass (finding above).
- Strong generated credential shape is accepted by tests using `secrets.token_hex(32)`.
- `docs/SECURITY.md` contains placeholders, not real/copy-pastable credentials; it explains generation and secret-store handling.
- Production startup validates configuration in the FastAPI lifespan before serving; invalid configuration raises and prevents startup.
- Credential settings use `SecretStr`; settings repr and validation errors are checked for redaction.
- User and webhook maps are separate, and overlap is rejected.
- HTTP auth resolves workspace solely from the user-token map; webhook workspace comes solely from the Alertmanager-token map. Tests cover forged workspace inputs and tenant separation, but integration execution needs PostgreSQL.
- Development defaults and Compose defaults remain available. The default webhook credential is development-only and fails the production shape validator if carried into production.
- Direct reproduction with `PYTHONPATH=backend uv run python` confirmed `0123456789abcdef` repeated four times is accepted by `validate_security_configuration()`.
