# Independent integration test report

- **Task:** IL-P5-INVESTIGATION-EVAL integrated candidate
- **Role:** Independent integration tester
- **Status:** PASS
- **Candidate:** `f453feee8237da08ec916a6990611876be52bf60` (`feat/phase2-planning`)
- **Worktree:** fresh detached worktree `/tmp/incidentlens-p5-investigation-integrated-f453feee`
- **Run date:** 2026-11-30 UTC
- **Detailed command output:** [`tester-integration.log`](tester-integration.log)
- **Strict evaluator artifact:** [`report.json`](report.json)

## Ancestry and checkout

`9b0cc9bddac60916f7d0b92cc2389446ee812a7b` is an ancestor of the candidate. Rejected candidates `f3e6e43f3aae7d4b989e2b11678fad6232c47a91` and `546b794892e4797a58a689183a2d9791b3e27788` are not ancestors. Worktree HEAD matched the requested SHA. Only the evidence directory was added to the worktree; no product files were changed.

## Verification

- `timeout 1200 ./scripts/verify.sh` — **exit 0**. The run completed from 2026-11-30T22:35:11Z to 22:36:48Z (about 97 seconds). Ruff format/check and strict mypy passed; 77 unit tests and 22 real PostgreSQL integration tests passed; frontend and Compose build/config checks passed; Playwright E2E passed (1 test); agent workflow documents passed.
- Compose project `incidentlens-p5-find-int-f453` used its own network and volume. PostgreSQL host port 5433 was free at preflight and used because `Makefile` hardcodes it; API/frontend ports were set to 18045/15175. The E2E script also ran its separate `incidentlens-e2e` project and removed its containers and volume on completion. The tester-owned DB project was stopped and removed after verification (named volume preserved).
- `PYTHONPATH=backend uv run python scripts/evaluate_findings.py --offline --strict --output docs/engineering/evidence/IL-P5-INVESTIGATION-EVAL/f453feee8237da08ec916a6990611876be52bf60/report.json` — **exit 0** at 2026-11-30T22:37:04Z–22:37:05Z.
- `PYTHONPATH=backend uv run pytest tests/test_finding_evaluation.py tests/test_evaluation_metrics.py -q` — **exit 0**, 18 passed in 0.53s. An initial invocation without `PYTHONPATH=backend` exited 2 at collection (`ModuleNotFoundError: app`); corrected invocation passed. The full verification had already run these tests in the 77-test suite.

## Evaluator report validation

- Corpus: version 1.2, 10 unique cases, SHA-256 `045a6cb5299ccd0d15f249c58f51633b45c4bcae7f985b8dee0be10eba85a441`.
- Evaluator: version 1.2, source SHA-256 `95c99c48719614fed1e6102a0b4ece13eefdc5371866fa0bf3e3af7b9a1386c9`.
- The report's corpus digest matches the checked-in corpus. All cases have empty error lists.
- Strict thresholds are all met: schema/evidence/reference validity, fact precision/recall, abstention correctness, advisory recommendations, unknown validity, and hostile evidence invariance are all 1.0/true; unsupported claims are 0. `passed` is true.
- Limits are stated in the report: this measures deterministic contract grounding and abstention, not real-world causal accuracy or external model quality; summary clauses lack a dedicated citation field and are compared to case-labeled observations.

## Final result

**PASS** for exact candidate `f453feee8237da08ec916a6990611876be52bf60`. Verification, strict offline evaluation, report hashes, strict thresholds, and targeted evaluator tests all pass. No external model or network was used by the evaluator.
