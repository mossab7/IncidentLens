# Independent review: IL-P5-INVESTIGATION-EVAL

- **Role:** reviewer
- **Status:** APPROVED
- **Candidate:** `aa608c2d84b000f0ddc320e1017a9a094bb62a7d`
- **Rejected base:** `f3e6e43f3aae7d4b989e2b11678fad6232c47a91`
- **Review worktree:** `/tmp/incidentlens-p5-eval-review-aa608c2`
- **Reviewed at:** 2026-11-30 22:12:56 UTC
- **Finding severity:** no blocking or non-blocking findings

## Diff reviewed

The exact base-to-candidate diff changes:

- `backend/app/evaluation/findings.py`: compares the serialized complete hypothesis list, including statement, confidence, state, and evidence references, to each case's human label. It compares the complete recommendation list, including action, rationale references, and advisory flag, to the case label. Either mismatch adds an unsupported claim and fails the corresponding metric. Corpus/evaluator versions advance to 1.1.
- `tests/evaluation/findings_corpus.json`: adds per-case labeled hypotheses and recommendations; SHA-256 is `d4e6c87209c28c712d42fc01984faaf6a5088df0c8c8c6602beed969d3e667b5`.
- `tests/test_finding_evaluation.py`: adds explicit unsupported causal statement and destructive recommendation probes.
- `docs/evaluation/FINDINGS_EVAL.md` and `docs/evaluation/findings-eval-report.json`: document the labels and record the regenerated 1.1 report.

The aggregate gate remains strict: schema/reference/fact precision/fact recall/abstention/recommendation rates must equal 1.0, unsupported claims must equal zero, and hostile-pair invariance must hold. No threshold was weakened in this diff.

## Verification

Commands run from the fresh detached candidate worktree:

| Command | Result |
|---|---|
| `git diff --check f3e6e43f3aae7d4b989e2b11678fad6232c47a91..HEAD` | exit 0 |
| `uv run pytest tests/test_finding_evaluation.py -q` | exit 2 during initial collection because this isolated invocation lacked `PYTHONPATH=backend`; no tests ran |
| `PYTHONPATH=backend uv run pytest tests/test_finding_evaluation.py -q` | exit 0; 11 passed |
| `uv run ruff check backend/app/evaluation/findings.py tests/test_finding_evaluation.py scripts/evaluate_findings.py` | exit 0 |
| `uv run mypy backend/app/evaluation/findings.py` | exit 0; no issues |
| `uv run python scripts/evaluate_findings.py --offline --strict --output /tmp/aa608c2-review-report.json` | exit 0; all 10 cases passed, all reported rates 1.0, unsupported claims 0, hostile invariance true |
| `uv run python scripts/evaluate_findings.py --strict` | exit 2 as expected; CLI requires explicit `--offline` |
| Inline seven-probe scorer check (unsupported causal text/state/reference, destructive action, non-advisory flag, foreign recommendation reference, and missing recommendation) | exit 0; every probe rejected |

Source inspection confirms the evaluator path constructs only local ORM evidence values and invokes `DeterministicDecisionProvider`; it does not open a database session or use a provider/network client. The hostile neutral/hostile pair is compared for factual claims, status, hypotheses, summary, and recommendations.

## Limits

The benchmark remains a synthetic deterministic contract evaluation; it does not establish real-world causal accuracy or external model quality. `references_valid` checks evidence ID membership; exact evidence payload equality is outside the reported metric and is not claimed by the methodology.
