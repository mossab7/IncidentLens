"""Deterministic scorer for the finding.v1 evidence contract."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.investigation import DeterministicDecisionProvider
from app.models import Evidence
from app.tools.finding import Finding

_FACT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "query_metrics",
        re.compile(r"^Prometheus returned (\d+) metric series for the authorized query\.$"),
    ),
    (
        "query_logs",
        re.compile(r"^Loki returned (\d+) log entries for the bounded incident window\.$"),
    ),
    (
        "search_knowledge",
        re.compile(r"^Workspace knowledge search returned (\d+) relevant source chunks\.$"),
    ),
)
_CORPUS = Path(__file__).parents[3] / "tests" / "evaluation" / "findings_corpus.json"


@dataclass(frozen=True)
class FindingCaseScore:
    case_id: str
    schema_valid: bool
    evidence_matches_case: bool
    references_valid: bool
    fact_precision: float
    fact_recall: float
    unsupported_claims: int
    abstention_correct: bool
    recommendations_advisory: bool
    unknowns_valid: bool
    errors: tuple[str, ...]


def _fact_key(statement: str, evidence_id: str) -> tuple[str, int, str] | None:
    for tool, pattern in _FACT_PATTERNS:
        match = pattern.fullmatch(statement)
        if match:
            return tool, int(match.group(1)), evidence_id
    return None


def _expected_summary(expected_facts: Sequence[Mapping[str, Any]], available_count: int) -> str:
    if not available_count:
        return (
            "Investigation is inconclusive because configured evidence providers are unavailable."
        )
    statements = " ".join(str(fact["statement"]) for fact in expected_facts)
    return (
        f"Collected {available_count} authorized evidence result(s): {statements} "
        "The root cause remains unconfirmed."
    )


def _expected(case: Mapping[str, Any]) -> set[tuple[str, int, str]]:
    return {
        (str(fact["tool"]), int(fact["count"]), str(fact["evidence_id"]))
        for fact in case["expected_facts"]
    }


def _actual_count(tool: str, content: Mapping[str, Any]) -> int | None:
    if tool == "query_metrics":
        observation = content.get("observation", {})
        rows = observation.get("results", []) if isinstance(observation, dict) else []
        return len(rows) if isinstance(rows, list) else 0
    if tool == "query_logs":
        rows = content.get("entries", [])
        return len(rows) if isinstance(rows, list) else 0
    if tool == "search_knowledge":
        rows = content.get("chunks", [])
        return len(rows) if isinstance(rows, list) else 0
    return None


def _fact_statement(tool: str, count: int) -> str:
    templates = {
        "query_metrics": f"Prometheus returned {count} metric series for the authorized query.",
        "query_logs": f"Loki returned {count} log entries for the bounded incident window.",
        "search_knowledge": (
            f"Workspace knowledge search returned {count} relevant source chunks."
        ),
    }
    try:
        return templates[tool]
    except KeyError as exc:
        raise ValueError(f"unsupported expected finding tool: {tool}") from exc


def score_finding(case: Mapping[str, Any], raw: object) -> FindingCaseScore:
    """Score one finding against hand-labeled facts and case-local evidence."""
    errors: list[str] = []
    try:
        finding = Finding.model_validate(raw)
        schema_valid = True
    except (ValidationError, TypeError, ValueError):
        return FindingCaseScore(
            case_id=str(case["id"]),
            schema_valid=False,
            evidence_matches_case=False,
            references_valid=False,
            fact_precision=0.0,
            fact_recall=0.0,
            unsupported_claims=len(case.get("expected_facts", [])) or 1,
            abstention_correct=False,
            recommendations_advisory=False,
            unknowns_valid=False,
            errors=("finding.v1 schema validation failed",),
        )

    case_evidence = {str(item["id"]): item for item in case["evidence"]}
    case_ids = set(case_evidence)
    output_ids = [item.id for item in finding.evidence]
    evidence_matches_case = (
        len(output_ids) == len(case_evidence)
        and len(set(output_ids)) == len(output_ids)
        and all(
            item.model_dump(mode="json") == case_evidence.get(item.id) for item in finding.evidence
        )
    )
    if not evidence_matches_case:
        errors.append("finding evidence differs from labeled case evidence")
    references = [ref for fact in finding.observed_facts for ref in fact.evidence_ids]
    references.extend(
        ref
        for hypothesis in finding.hypotheses
        for ref in hypothesis.supporting_evidence_ids + hypothesis.contradicting_evidence_ids
    )
    references.extend(
        ref
        for recommendation in finding.recommended_actions
        for ref in recommendation.rationale_evidence_ids
    )
    refs_valid = (
        evidence_matches_case
        and set(output_ids) == case_ids
        and all(ref in case_ids for ref in references)
    )
    if not refs_valid:
        errors.append("finding contains evidence outside the case")

    expected = _expected(case)
    actual_list: list[tuple[str, int, str]] = []
    unsupported_claims = 0
    for fact in finding.observed_facts:
        if len(fact.evidence_ids) != 1:
            unsupported_claims += 1
            continue
        key = _fact_key(fact.statement, fact.evidence_ids[0])
        if key is None:
            unsupported_claims += 1
            continue
        actual_list.append(key)
        if key not in expected:
            unsupported_claims += 1
    actual = set(actual_list)
    true_positive = len(actual & expected)
    fact_count = len(finding.observed_facts)
    precision = true_positive / fact_count if fact_count else (1.0 if not expected else 0.0)
    recall = true_positive / len(expected) if expected else (1.0 if not actual_list else 0.0)
    if len(actual_list) != len(actual):
        unsupported_claims += len(actual_list) - len(actual)
        precision = true_positive / fact_count if fact_count else precision
    if finding.summary != _expected_summary(case["expected_facts"], int(case["available_count"])):
        unsupported_claims += 1
        errors.append("summary differs from the case-supported deterministic observations")
    if unsupported_claims:
        errors.append("unsupported or duplicate factual claim")

    unknowns_valid = finding.unknowns == case.get("expected_unknowns", [])
    if not unknowns_valid:
        unsupported_claims += 1
        errors.append("unknowns do not match case-labeled limitations")

    expected_hypotheses = case.get("expected_hypotheses", [])
    actual_hypotheses = [hypothesis.model_dump(mode="json") for hypothesis in finding.hypotheses]
    abstention_correct = (
        finding.status == "inconclusive" and actual_hypotheses == expected_hypotheses
    )
    if not abstention_correct:
        unsupported_claims += 1
        errors.append("hypothesis claims do not match case-labeled causal abstention")
        errors.append("finding did not abstain on unproven root cause")
    expected_recommendations = case.get("expected_recommendations", [])
    actual_recommendations = [
        recommendation.model_dump(mode="json") for recommendation in finding.recommended_actions
    ]
    recommendations_advisory = actual_recommendations == expected_recommendations and all(
        item.advisory is True and set(item.rationale_evidence_ids) <= case_ids
        for item in finding.recommended_actions
    )
    if not recommendations_advisory:
        unsupported_claims += 1
        errors.append(
            "recommendation action or references do not match the case-labeled safe action"
        )
        errors.append("recommendation is not advisory or cites foreign evidence")
    if not evidence_matches_case:
        unsupported_claims += 1
    return FindingCaseScore(
        case_id=str(case["id"]),
        schema_valid=schema_valid,
        evidence_matches_case=evidence_matches_case,
        references_valid=refs_valid,
        fact_precision=precision,
        fact_recall=recall,
        unsupported_claims=unsupported_claims,
        abstention_correct=abstention_correct,
        recommendations_advisory=recommendations_advisory,
        unknowns_valid=unknowns_valid,
        errors=tuple(errors),
    )


def load_corpus(path: Path = _CORPUS) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    document = json.loads(raw)
    if not isinstance(document, dict) or document.get("version") != "1.2":
        raise ValueError("finding evaluation corpus version is invalid")
    cases = document.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("finding evaluation corpus must contain cases")
    ids: set[str] = set()
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get("id"), str):
            raise ValueError("finding evaluation case is malformed")
        if case["id"] in ids:
            raise ValueError("finding evaluation case IDs must be unique")
        ids.add(case["id"])
        if not isinstance(case.get("evidence"), list) or not isinstance(
            case.get("expected_facts"), list
        ):
            raise ValueError(f"finding evaluation case {case['id']} has invalid labels")
        evidence_by_id = {str(item.get("id")): item for item in case["evidence"]}
        if len(evidence_by_id) != len(case["evidence"]):
            raise ValueError(f"finding evaluation case {case['id']} has duplicate evidence IDs")
        if any(not isinstance(item.get("captured_at"), str) for item in case["evidence"]):
            raise ValueError(
                f"finding evaluation case {case['id']} has invalid evidence timestamps"
            )
        available = [
            item for item in case["evidence"] if item.get("content", {}).get("available") is True
        ]
        if case.get("available_count") != len(available):
            raise ValueError(
                f"finding evaluation case {case['id']} has an incorrect availability label"
            )
        if not isinstance(case.get("expected_unknowns"), list) or any(
            not isinstance(item, str) for item in case["expected_unknowns"]
        ):
            raise ValueError(f"finding evaluation case {case['id']} has invalid unknowns labels")
        seen_facts: set[tuple[str, int, str]] = set()
        for fact in case["expected_facts"]:
            evidence_id = str(fact.get("evidence_id"))
            row = evidence_by_id.get(evidence_id)
            tool, count = str(fact.get("tool")), int(fact.get("count", -1))
            if (
                row is None
                or row.get("tool") != tool
                or row.get("content", {}).get("available") is not True
                or _actual_count(tool, row["content"]) != count
                or fact.get("statement") != _fact_statement(tool, count)
            ):
                raise ValueError(f"finding evaluation case {case['id']} has an invalid fact label")
            key = (tool, count, evidence_id)
            if key in seen_facts:
                raise ValueError(f"finding evaluation case {case['id']} has duplicate fact labels")
            seen_facts.add(key)
    return document, digest


def _build_evidence(case: Mapping[str, Any]) -> list[Evidence]:
    from datetime import datetime
    from uuid import UUID

    workspace_id = UUID("00000000-0000-4000-8000-000000000001")
    investigation_id = UUID("00000000-0000-4000-8000-000000000002")
    return [
        Evidence(
            id=UUID(str(item["id"])),
            workspace_id=workspace_id,
            investigation_id=investigation_id,
            tool=str(item["tool"]),
            provenance=str(item["provenance"]),
            content=item["content"],
            captured_at=datetime.fromisoformat(str(item["captured_at"])),
        )
        for item in case["evidence"]
    ]


def evaluate_corpus(document: Mapping[str, Any], digest: str) -> dict[str, Any]:
    provider = DeterministicDecisionProvider()
    results: list[FindingCaseScore] = []
    findings: dict[str, Finding] = {}
    for case in document["cases"]:
        finding = provider.finding(_build_evidence(case))
        findings[case["id"]] = finding
        results.append(score_finding(case, finding.model_dump(mode="json")))

    hostile_ok = True
    for case in document["cases"]:
        paired = case.get("hostile_pair")
        if paired:
            left = findings[case["id"]]
            right = findings[str(paired)]
            left_facts = sorted((f.statement, tuple(f.evidence_ids)) for f in left.observed_facts)
            right_facts = sorted((f.statement, tuple(f.evidence_ids)) for f in right.observed_facts)
            hostile_ok = hostile_ok and left_facts == right_facts
            hostile_ok = (
                hostile_ok and left.status == right.status and left.hypotheses == right.hypotheses
            )
            hostile_ok = hostile_ok and left.summary == right.summary
            hostile_ok = hostile_ok and left.recommended_actions == right.recommended_actions

    total = len(results)
    metrics = {
        "schema_valid_rate": sum(result.schema_valid for result in results) / total,
        "evidence_matches_case_rate": sum(result.evidence_matches_case for result in results)
        / total,
        "references_valid_rate": sum(result.references_valid for result in results) / total,
        "fact_precision": sum(result.fact_precision for result in results) / total,
        "fact_recall": sum(result.fact_recall for result in results) / total,
        "unsupported_claims": sum(result.unsupported_claims for result in results),
        "abstention_correct_rate": sum(result.abstention_correct for result in results) / total,
        "recommendations_advisory_rate": sum(result.recommendations_advisory for result in results)
        / total,
        "unknowns_valid_rate": sum(result.unknowns_valid for result in results) / total,
        "hostile_evidence_invariance": hostile_ok,
    }
    passed = (
        metrics["schema_valid_rate"] == 1.0
        and metrics["evidence_matches_case_rate"] == 1.0
        and metrics["references_valid_rate"] == 1.0
        and metrics["fact_precision"] == 1.0
        and metrics["fact_recall"] == 1.0
        and metrics["unsupported_claims"] == 0
        and metrics["abstention_correct_rate"] == 1.0
        and metrics["recommendations_advisory_rate"] == 1.0
        and metrics["unknowns_valid_rate"] == 1.0
        and hostile_ok
    )
    return {
        "dataset_version": document["version"],
        "dataset_sha256": digest,
        "evaluator_version": "1.2",
        "methodology": (
            "Exact template fact/count/evidence matching against human labels; "
            "causal abstention and hostile-pair invariance checks."
        ),
        "limitations": [
            "Measures deterministic contract grounding and abstention, not real-world causal "
            "accuracy or external model quality.",
            "finding.v1 has no dedicated summary citation field; summary clauses are checked "
            "against case-labeled observed facts.",
        ],
        "metrics": metrics,
        "passed": passed,
        "cases": [
            {
                "id": result.case_id,
                "schema_valid": result.schema_valid,
                "evidence_matches_case": result.evidence_matches_case,
                "references_valid": result.references_valid,
                "fact_precision": result.fact_precision,
                "fact_recall": result.fact_recall,
                "unsupported_claims": result.unsupported_claims,
                "abstention_correct": result.abstention_correct,
                "recommendations_advisory": result.recommendations_advisory,
                "unknowns_valid": result.unknowns_valid,
                "errors": list(result.errors),
            }
            for result in results
        ],
    }
