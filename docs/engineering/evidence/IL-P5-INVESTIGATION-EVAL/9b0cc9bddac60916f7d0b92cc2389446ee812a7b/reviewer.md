# Independent review: IL-P5-INVESTIGATION-EVAL

- **Status:** APPROVED
- **Reviewer:** independent reviewer
- **Reviewed at:** 2026-11-30 22:33:04 UTC
- **Candidate:** `9b0cc9bddac60916f7d0b92cc2389446ee812a7b`
- **Base:** `4919a4d0fe5cf88695e4a73e64fd58ba42d071ce`
- **Diff scope:** seven added files: deterministic finding scorer, offline CLI, finding-evaluation tests, v1.2 synthetic corpus, methodology documentation, and generated JSON report.

## Findings

No CRITICAL, HIGH, MEDIUM, or LOW findings.

## Review notes

- Confirmed the candidate is the exact reviewed HEAD in a detached worktree. Both rejected commits, `f3e6e43f3aae7d4b989e2b11678fad6232c47a91` and `546b794892e4797a58a689183a2d9791b3e27788`, exist in the repository but are not ancestors of the candidate.
- Inspected output comparison: evidence IDs must be unique and complete, and every emitted Pydantic evidence record is compared in JSON mode against the case's full gold record (ID, tool, timestamp, provenance, and content). Fact evidence references are constrained to those case IDs; one exact evidence ID is required per scored fact. Foreign evidence, omissions, modifications, and duplicates fail.
- Inspected scoring and corpus labels: exact tool/count/evidence fact tuples are checked; precision and recall penalize unsupported, missing, and duplicate claims. Summary text is checked against the labeled observations. Unknowns, inconclusive hypothesis text/state/confidence/references, and advisory recommendation text/flags/references are compared against case-specific gold labels. The strict aggregate gate includes each of these rates and requires zero unsupported claims.
- Corpus coverage includes each provider unavailable, partial availability, successful empty results, no evidence, contradictory observations, and a neutral/hostile retrieved-text pair. Hostile pair scoring compares facts, status, hypotheses, summary, and actions. Corpus SHA-256 recomputes to `045a6cb5299ccd0d15f249c58f51633b45c4bcae7f985b8dee0be10eba85a441`, matching the committed report. The corpus and docs identify the fixtures as synthetic; conclusions are appropriately limited to deterministic contract grounding and abstention.
- Offline isolation is credible from the inspected call path: corpus loading and direct invocation of `DeterministicDecisionProvider.finding` on in-memory ORM evidence objects; no session, tool execution, provider client, or network call is involved. CLI explicitly requires `--offline` and strict mode gates exit status.
- Reviewed the committed report and tests; the report has all per-case and aggregate gates passing. The tester's separate run record covers focused/unit checks, malformed/fabricated evidence and unsafe-action probes, and static checks. I did not rerun tests as part of this read-only review.

## Limits

This evaluation validates the deterministic provider against synthetic, hand-labeled fixtures. It does not establish live provider reliability, causal correctness, retrieval relevance, or external model quality; the documentation states these limits.
