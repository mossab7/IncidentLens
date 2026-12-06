# Independent review: IL-P5-INVESTIGATION-EVAL

- Role: reviewer
- Status: **CHANGES_REQUIRED**
- Candidate SHA: `546b794892e4797a58a689183a2d9791b3e27788`
- Comparison base: `54261ae0562bb47348adcd8689e78cbfe47086c4`
- Reviewed at: 2026-11-30 22:18:56 UTC
- Worktree: fresh detached `/tmp/incidentlens-p5-finding-clean-review-546b794`
- Rejected SHA `f3e6e43f3aae7d4b989e2b11678fad6232c47a91` ancestor check: **false** (`git merge-base --is-ancestor` exit 1)

## Findings

### MEDIUM — Scorer accepts fabricated output evidence under a valid case ID

File: `backend/app/evaluation/findings.py`, `score_finding` evidence validation (around lines 111–124).

The scorer checks only that output evidence IDs are a subset of the case IDs. It does not compare each emitted evidence item's `tool`, `content`, `provenance`, or timestamp with the labeled case evidence. I changed the embedded content of the metrics evidence while retaining its valid ID; scoring still returned `references_valid=True`, fact precision/recall `1.0`, and zero unsupported claims. Thus the evaluator can approve fact references whose attached evidence contradicts the fact, which defeats the exact evidence-grounding gate. Validate evidence objects against the case labels (at minimum ID, tool, and content) and add a regression test.

### MEDIUM — `unknowns` can contain unsupported factual assertions and are not scored

File: `backend/app/evaluation/findings.py`, `score_finding` (around lines 111–176).

The finding schema allows arbitrary strings in `unknowns`, but the scorer never inspects this field. I replaced an otherwise valid finding's unknowns with `The database is compromised.`; the result still had zero unsupported claims and no errors. Since these are user-visible assertions, label expected unknowns or constrain/check them against case evidence, and add a regression test. The same omission means the claimed unsupported-claim total does not cover all finding prose.

## Checks and evidence

- `git diff --check 54261ae0562bb47348adcd8689e78cbfe47086c4..546b794892e4797a58a689183a2d9791b3e27788` — exit 0.
- `uv run python scripts/evaluate_findings.py --offline --strict` — exit 0; report passed with all aggregate metrics at 1.0/zero unsupported claims before the adversarial mutations described above.
- `PYTHONPATH=backend uv run pytest tests/test_finding_evaluation.py -q` — exit 0; 11 passed.
- Initial `uv run pytest tests/test_finding_evaluation.py -q` from repository root — collection failed (`ModuleNotFoundError: app`); focused rerun with `PYTHONPATH=backend` passed. This appears to be repository test-path configuration rather than a candidate-only regression.
- Manual adversarial scorer probes: modified embedded evidence was accepted with perfect fact scores; unsupported `unknowns` text was accepted with zero unsupported claims.
- Review confirmed the v1.1 corpus digest is emitted and verified from raw corpus bytes, hypothesis prose/confidence/state/evidence-reference labels and recommendation action/advisory/reference labels are compared exactly, and the CLI requires `--offline` and returns nonzero on strict gate failure.
- The implementation contains no database/provider/network invocation path. Scope is limited to the new evaluator, corpus, docs, report, and tests; `git diff --check` is clean. No unrelated behavior weakening or security regression was found beyond the scorer coverage gaps above.

## Required repair

Bind output evidence objects to their labeled case evidence and include `unknowns` in the unsupported-claim contract. Add tests reproducing both accepted mutations, then rerun the offline strict CLI and focused tests on the repaired candidate. This report applies only to the exact SHA above.
