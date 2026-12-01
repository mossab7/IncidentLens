# Independent review — IL-P4-SEC-AUTH

- Candidate: `366e0c3154af520f2ea70693e4bb1b0232d026aa`
- Exact base: `f69b5ec4daf036afef744faecdee807f6d9620d6`
- Candidate parent is the exact base; ancestry check passed.
- `git diff --check BASE CANDIDATE` passed.
- Inspected the seven-file candidate diff in a detached clean worktree. No generated files are part of the diff; worktree was clean before this report.

## Decision: CHANGES_REQUIRED

### MEDIUM — placeholder rejection is a short denylist, not a reliable placeholder check

`backend/app/config.py::_validated_token_map` rejects a few exact substrings (`change-me`, `placeholder`, `example-token`, `replace-with`, `use-a-separate`) and prefixes `dev-token`/`test-token`. The acceptance criterion requires production to reject placeholder user and Alertmanager tokens. Other plainly illustrative credentials such as `this-is-an-example-credential-string` or `your-production-user-token-here-please` satisfy the minimum length, workspace syntax, and whitespace rules and contain none of the blocked strings, so the validator accepts them. This leaves the stated production fail-closed guarantee dependent on an incomplete and easily bypassed string list.

Make production credential validation reject the documented placeholder class robustly (prefer an explicit credential format/entropy contract or a sufficiently comprehensive placeholder policy), and add regression cases for representative example/your-token values in both maps. Keep errors generic so rejected credential contents are not exposed.

## Reviewed areas

- Production validation runs in FastAPI lifespan before serving; invalid mode is rejected by the `Literal` setting, and invalid maps raise generic errors.
- `SecretStr` is used for all three credential maps; validation errors do not interpolate token contents. Settings representation is masked by Pydantic.
- User and webhook maps are independently selected in production and overlap is rejected. Bearer auth and webhook auth look up the credential-derived slug; request headers/body do not select the tenant. The webhook applies the mapped workspace to alerts and ignores payload workspace fields.
- Compose retains development defaults for the local/demo stack and wires production settings through explicit environment variables.
- `docs/SECURITY.md` labels its angle-bracket values as placeholders to replace; the sample shape maps to parser syntax after replacement.
- No implementation edits were made. Focused Python tests were not run in this reviewer worktree because `python` is unavailable on PATH; no Docker E2E was run, as instructed.
