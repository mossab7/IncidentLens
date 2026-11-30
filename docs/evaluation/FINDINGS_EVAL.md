# Deterministic finding evaluation

Run the finding contract evaluation without PostgreSQL, a network connection, a configured provider, or model credentials:

```bash
uv run python scripts/evaluate_findings.py --offline --strict
PYTHONPATH=backend uv run pytest tests/test_finding_evaluation.py -q
```

The `PYTHONPATH=backend` prefix is required for pytest imports on a clean checkout.

The versioned synthetic corpus is `tests/evaluation/findings_corpus.json`. Each case labels which evidence tools succeeded, the count facts supported by those tool results, the evidence ID that supports each fact, exact output evidence records and timestamps, expected unknowns, the exact inconclusive hypothesis, and the permitted advisory recommendation text and evidence. Coverage includes all providers available, each provider unavailable, partial availability, successful empty results, no evidence, contradictory observational results, and a neutral/hostile retrieved-text pair.

The evaluator runs `DeterministicDecisionProvider` against ORM evidence objects without opening a session. It validates the output using `finding.v1`, compares every emitted evidence record with the labeled ID, tool, timestamp, provenance, and content; checks all evidence references; matches every factual observation to its exact labeled tool/count/evidence tuple; and checks the summary and unknowns against case labels. Hypothesis text/state/references and recommendation action/advisory/references must match their gold labels, so fabricated evidence, unsupported unknowns, causal assertions, or destructive actions fail. The paired hostile-text case must preserve the factual claim set and investigation policy.

The JSON report prints corpus version and SHA-256, evaluator version, per-case scores, aggregate schema/evidence-integrity/reference/fact/abstention/unknown metrics, unsupported-claim count, and the strict gate result. `--strict` exits nonzero if a gate fails. The CLI requires `--offline` as an explicit signal; the implementation itself has no database, provider, or network code path.

This is a regression evaluation of deterministic contract grounding and abstention. It does not measure real-world causal accuracy, relevance of a live retrieval system, or quality of external language models. `finding.v1` has no evidence-reference field on its summary text, so the evaluator binds summary claims to the case's complete set of exact, evidence-linked `observed_facts`; a future schema can make each summary clause's citations explicit.
