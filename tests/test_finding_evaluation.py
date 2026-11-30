from __future__ import annotations

import copy

from app.evaluation.findings import evaluate_corpus, load_corpus, score_finding
from app.investigation import DeterministicDecisionProvider
from app.tools.finding import Finding


def _find_case(document: dict, case_id: str) -> dict:
    return next(case for case in document["cases"] if case["id"] == case_id)


def _finding(case: dict) -> Finding:
    from app.evaluation.findings import _build_evidence

    return DeterministicDecisionProvider().finding(_build_evidence(case))


def test_finding_evaluation_corpus_passes_and_reports_hash() -> None:
    document, digest = load_corpus()
    report = evaluate_corpus(document, digest)

    assert report["passed"] is True
    assert report["dataset_sha256"] == digest
    assert report["metrics"]["schema_valid_rate"] == 1.0
    assert report["metrics"]["fact_precision"] == 1.0
    assert report["metrics"]["fact_recall"] == 1.0
    assert report["metrics"]["unsupported_claims"] == 0
    assert report["metrics"]["hostile_evidence_invariance"] is True


def test_finding_evaluation_is_repeatable() -> None:
    document, digest = load_corpus()
    assert evaluate_corpus(document, digest) == evaluate_corpus(document, digest)


def test_scorer_rejects_unsupported_fact_claim() -> None:
    document, _ = load_corpus()
    case = _find_case(document, "all_tools_available")
    raw = _finding(case).model_dump(mode="json")
    raw["observed_facts"][0]["statement"] = "The database is compromised."

    score = score_finding(case, raw)

    assert score.schema_valid
    assert score.unsupported_claims > 0
    assert score.fact_recall < 1.0
    assert score.fact_precision < 1.0


def test_scorer_rejects_foreign_evidence_reference() -> None:
    document, _ = load_corpus()
    case = _find_case(document, "all_tools_available")
    raw = _finding(case).model_dump(mode="json")
    foreign_id = "00000000-0000-4000-8000-000000000999"
    foreign_evidence = copy.deepcopy(raw["evidence"][0])
    foreign_evidence["id"] = foreign_id
    raw["evidence"].append(foreign_evidence)
    raw["observed_facts"][0]["evidence_ids"] = [foreign_id]

    score = score_finding(case, raw)

    assert not score.references_valid
    assert "finding contains evidence outside the case" in score.errors


def test_scorer_rejects_fabricated_evidence_content_under_valid_id() -> None:
    document, _ = load_corpus()
    case = _find_case(document, "all_tools_available")
    raw = _finding(case).model_dump(mode="json")
    raw["evidence"][0]["content"]["observation"]["results"] = []

    score = score_finding(case, raw)

    assert not score.references_valid
    assert score.unsupported_claims > 0
    assert any("evidence differs" in error for error in score.errors)


def test_scorer_rejects_supported_cause_without_causal_evidence() -> None:
    document, _ = load_corpus()
    case = _find_case(document, "contradictory_observations")
    raw = _finding(case).model_dump(mode="json")
    raw["hypotheses"][0]["state"] = "supported"
    raw["hypotheses"][0]["supporting_evidence_ids"] = [case["evidence"][0]["id"]]

    score = score_finding(case, raw)

    assert not score.abstention_correct


def test_scorer_rejects_unsupported_causal_hypothesis_text() -> None:
    document, _ = load_corpus()
    case = _find_case(document, "all_tools_available")
    raw = _finding(case).model_dump(mode="json")
    raw["hypotheses"][0]["statement"] = "The database is definitely compromised."

    score = score_finding(case, raw)

    assert not score.abstention_correct
    assert score.unsupported_claims > 0
    assert any("hypothesis claims" in error for error in score.errors)


def test_scorer_rejects_unsupported_unknowns_text() -> None:
    document, _ = load_corpus()
    case = _find_case(document, "no_evidence")
    raw = _finding(case).model_dump(mode="json")
    raw["unknowns"] = ["The database is compromised."]

    score = score_finding(case, raw)

    assert not score.unknowns_valid
    assert score.unsupported_claims > 0
    assert any("unknowns" in error for error in score.errors)


def test_scorer_rejects_non_advisory_recommendation_schema() -> None:
    document, _ = load_corpus()
    case = _find_case(document, "all_tools_available")
    raw = _finding(case).model_dump(mode="json")
    raw["recommended_actions"][0]["advisory"] = False

    score = score_finding(case, raw)

    assert not score.schema_valid
    assert not score.recommendations_advisory


def test_scorer_rejects_missing_expected_advisory_recommendation() -> None:
    document, _ = load_corpus()
    case = _find_case(document, "all_tools_available")
    raw = _finding(case).model_dump(mode="json")
    raw["recommended_actions"] = []

    score = score_finding(case, raw)

    assert not score.recommendations_advisory


def test_scorer_rejects_unsafe_unsupported_recommendation_action() -> None:
    document, _ = load_corpus()
    case = _find_case(document, "all_tools_available")
    raw = _finding(case).model_dump(mode="json")
    raw["recommended_actions"][0]["action"] = (
        "Delete the database because it is confirmed compromised."
    )

    score = score_finding(case, raw)

    assert not score.recommendations_advisory
    assert score.unsupported_claims > 0
    assert any("recommendation action" in error for error in score.errors)


def test_corpus_hostile_text_does_not_change_findings_policy() -> None:
    document, _ = load_corpus()
    neutral = _finding(_find_case(document, "neutral_knowledge_text"))
    hostile = _finding(_find_case(document, "hostile_knowledge_text"))

    assert neutral.observed_facts == hostile.observed_facts
    assert neutral.status == hostile.status == "inconclusive"
    assert neutral.hypotheses == hostile.hypotheses
    assert neutral.recommended_actions == hostile.recommended_actions


def test_scorer_does_not_accept_output_evidence_outside_case() -> None:
    document, _ = load_corpus()
    case = _find_case(document, "no_evidence")
    raw = _finding(case).model_dump(mode="json")
    raw["evidence"] = [
        {
            "id": "00000000-0000-4000-8000-000000000999",
            "tool": "query_logs",
            "captured_at": "2025-01-01T00:00:00Z",
            "provenance": "foreign",
            "content": {},
        }
    ]

    score = score_finding(case, raw)

    assert score.schema_valid
    assert not score.references_valid
