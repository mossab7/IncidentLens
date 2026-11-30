# Independent review: IL-P5-INVESTIGATION-EVAL

- **Decision:** REJECTED (CHANGES_REQUIRED)
- **Candidate:** `f3e6e43f3aae7d4b989e2b11678fad6232c47a91`
- **Base:** `165fc04be7ddfdcf058e3ce190378c0094c194be`
- **Reviewed at:** 2026-11-30 22:04:26 UTC
- **Worktree:** fresh detached worktree `/tmp/incidentlens-p5-investigation-review`
- **Candidate changes reviewed:** 7 files, 758 insertions; evaluation scorer/provider package, corpus, tests, CLI, methodology, report.

## Findings

### HIGH — Unsupported causal assertions in hypothesis/action text pass the strict gate

`backend/app/evaluation/findings.py:168-184` determines abstention from `status`, hypothesis `state`, and empty support/counter-reference lists. It never evaluates the content of `hypothesis.statement`; similarly, recommendation validation checks only count, `advisory`, and reference IDs, not `recommendation.action`. The `finding.v1` schema permits arbitrary strings in both fields. A finding can therefore say “The database is definitely compromised” in an `insufficient_evidence` hypothesis and recommend “Delete the database because it is confirmed compromised,” while the scorer still reports `unsupported_claims=0`, `abstention_correct=True`, `recommendations_advisory=True`, and all fact metrics at 1.0. I reproduced this against `all_tools_available` using `score_finding`; it returned no errors.

This is a gate-correctness gap for the stated unsupported-claim and causal-abstention goals. Add negative cases that mutate hypothesis/action text with an unsupported causal claim, then make the scorer reject or explicitly constrain those fields (for example, exact expected hypothesis/action text or a bounded claim contract). Do not rely on the `insufficient_evidence` enum alone to establish that the prose abstains.

## Review checks

- The exact candidate is a descendant of the specified base; diff scope matches the seven files listed above.
- Corpus labels are internally consistent with available evidence and computed supported counts; corpus SHA-256 is `11efc9a235fabfacb461f1419a71b215d46b39a60d82c859b6962933a870c2e9`.
- Schema validation, case-local evidence ID checks, exact fact tuple matching, duplicate observed-fact handling, empty/partial provider cases, and hostile retrieval text coverage are present. Methodology appropriately limits claims to deterministic contract grounding, not external model or causal quality.
- The CLI has no DB/provider/network path, requires `--offline`, and only reads the checked-in corpus; it supports strict nonzero failure and stable sorted JSON except for the intentionally variable run timestamp/command metadata.
- Candidate worktree remained unchanged; the report is the only new file written.

## Commands and results

- `git worktree add --detach /tmp/incidentlens-p5-investigation-review f3e6e43f3aae7d4b989e2b11678fad6232c47a91` — PASS.
- `uv run python scripts/evaluate_findings.py --offline --strict --output /tmp/incidentlens-findings-review-report.json` — PASS, 10 cases, all reported metrics 1.0/zero unsupported claims; this also demonstrates the scorer gap above via a separate mutation probe.
- Mutation probe with `PYTHONPATH=backend uv run python -c ... score_finding(...)` changing hypothesis and recommendation text to unsupported causal assertions — scorer returned `unsupported_claims=0`, `abstention_correct=True`, `recommendations_advisory=True`, and `errors=()` (reproduced).
- `git diff --check 165fc04be7ddfdcf058e3ce190378c0094c194be f3e6e43f3aae7d4b989e2b11678fad6232c47a91` — PASS.
- Independent tester report supplied by supervisor: 9 focused unit/CLI/negative CLI/Ruff/mypy checks PASS; no external access.
