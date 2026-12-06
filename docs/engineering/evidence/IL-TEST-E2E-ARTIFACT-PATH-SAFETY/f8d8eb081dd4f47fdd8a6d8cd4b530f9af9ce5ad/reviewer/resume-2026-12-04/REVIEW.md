# Independent review — artifact-path safety child

- **Disposition:** APPROVED
- **Candidate SHA:** `f8d8eb081dd4f47fdd8a6d8cd4b530f9af9ce5ad`
- **Parent:** `e04459b002d94d7518afe37f329287d95ce9656a`
- **Reviewed:** 2026-12-04T11:37:41Z (read-only source review)
- **Scope:** Exact candidate diff in `tests/test_run_e2e_cleanup.py` plus `scripts/run-e2e.sh` path-validation context. No tests were run and tester evidence was not consulted.

## Findings

No blocking or non-blocking findings.

The regression now creates a UUID-named directory under the repository only after verifying that the generated path does not exist. It writes a sentinel file, invokes the runner with that path, and asserts the rejection message, preserved sentinel contents, and absence of the Docker stub's call log. The runner resolves both repository and artifact paths and exits with `must be outside the repository` before the first Compose or Docker command. Cleanup is in a `finally` block and removes only this UUID path after this test successfully created it; it no longer deletes a fixed shared path. The `mkdir()` call is exclusive by default, so a collision after the preliminary `exists()` check raises instead of adopting or deleting a pre-existing directory.

## Review limitations

This approves the safety properties of the scoped source diff only. It does not establish that the test executed successfully, nor approve the parent E2E task, real Compose/API/browser behavior, or the full verification gate.

## Ancestry

This branch candidate has rejected SHAs `b253d07e09db199a704f1fd8a12e2ee88b33a46d`, `b448c1ad94f72f10f67cb2809f67c080333170df`, and `f7bff28195a258b845df926d04749ba7e8d533b5` in its ancestry. Read-only `git merge-base --is-ancestor` checks confirmed each listed SHA is an ancestor. These are inherited history from the prior one-stack recovery series; this child diff introduces only the artifact-path cleanup regression. Do not fast-forward this branch into the accepted product branch. Any eventual integration must reconstruct the approved changes from the accepted base, exclude rejected changes, and obtain fresh exact-SHA verification and review.
