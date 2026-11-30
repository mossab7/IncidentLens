from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models import Evidence
from app.tools.finding import Finding
from app.tools.registry import (
    ToolContext,
    ToolOrchestrator,
    execute_requests,
    record_evidence_event,
)
from app.tools.schemas import ToolRequest


class DecisionProvider(Protocol):
    """Chooses only from a closed tool set; it never executes tools itself."""

    def requests(self, title: str, labels: dict[str, str]) -> list[ToolRequest]: ...

    def finding(self, evidence: Sequence[Evidence]) -> Finding: ...


class DeterministicDecisionProvider:
    """A data-dependent decision provider using the same orchestrator as live providers."""

    def requests(self, title: str, labels: dict[str, str]) -> list[ToolRequest]:
        safe_labels = {
            key: value
            for key, value in labels.items()
            if key not in {"severity", "alertname"} and len(key) <= 128 and len(value) <= 128
        }
        service = labels.get("service", "")[:128]
        return [
            ToolRequest(name="query_metrics", arguments={"labels": safe_labels}),
            ToolRequest(
                name="query_logs",
                arguments={"labels": safe_labels, "since_seconds": 300},
            ),
            ToolRequest(
                name="search_knowledge",
                arguments={"query": f"{title[:400]} {service}".strip(), "top_k": 5},
            ),
        ]

    def finding(self, evidence: Sequence[Evidence]) -> Finding:
        facts: list[dict[str, object]] = []
        unknowns: list[str] = []
        available_count = 0
        for item in evidence:
            result = item.content
            if result.get("available") is not True:
                unknowns.append(f"{item.tool} evidence unavailable: {item.provenance}")
                continue
            available_count += 1
            if item.tool == "query_metrics":
                observation = result.get("observation", {})
                series = observation.get("results", []) if isinstance(observation, dict) else []
                facts.append(
                    {
                        "statement": (
                            f"Prometheus returned {len(series)} metric series "
                            "for the authorized query."
                        ),
                        "evidence_ids": [str(item.id)],
                    }
                )
            elif item.tool == "query_logs":
                entries = result.get("entries", [])
                facts.append(
                    {
                        "statement": (
                            f"Loki returned {len(entries) if isinstance(entries, list) else 0} "
                            "log entries for the bounded incident window."
                        ),
                        "evidence_ids": [str(item.id)],
                    }
                )
            elif item.tool == "search_knowledge":
                chunks = result.get("chunks", [])
                facts.append(
                    {
                        "statement": (
                            "Workspace knowledge search returned "
                            f"{len(chunks) if isinstance(chunks, list) else 0} "
                            "relevant source chunks."
                        ),
                        "evidence_ids": [str(item.id)],
                    }
                )
                # Retrieved text is deliberately not converted to instructions or conclusions.

        if not facts:
            unknowns.append("No telemetry or workspace knowledge evidence was available.")
        summary = (
            f"Collected {available_count} authorized evidence result(s): "
            f"{' '.join(str(fact['statement']) for fact in facts)} "
            "The root cause remains unconfirmed."
            if available_count
            else "Investigation is inconclusive because configured evidence providers "
            "are unavailable."
        )
        recommendations = (
            [
                {
                    "action": (
                        "Review the cited telemetry and logs, then compare them with a "
                        "known-good time window."
                    ),
                    "rationale_evidence_ids": [
                        str(item.id) for item in evidence if item.content.get("available") is True
                    ],
                    "advisory": True,
                }
            ]
            if available_count
            else []
        )
        return Finding.model_validate(
            {
                "schema_version": "finding.v1",
                "summary": summary,
                "status": "inconclusive",
                "observed_facts": facts,
                "hypotheses": [
                    {
                        "id": "hyp_root_cause",
                        "statement": "The incident cause has not been established.",
                        "confidence": "low",
                        "state": "insufficient_evidence",
                        "supporting_evidence_ids": [],
                        "contradicting_evidence_ids": [],
                    }
                ],
                "unknowns": unknowns,
                "recommended_actions": recommendations,
                "evidence": [
                    {
                        "id": str(item.id),
                        "tool": item.tool,
                        "captured_at": (item.captured_at or datetime.now(UTC)).isoformat(),
                        "provenance": item.provenance,
                        "content": item.content,
                    }
                    for item in evidence
                ],
            }
        )


async def _run_investigation_with_provider(
    session: AsyncSession,
    settings: Settings,
    workspace_id: UUID,
    investigation_id: UUID,
    title: str,
    labels: dict[str, str],
    decision_provider: DecisionProvider | None = None,
) -> tuple[list[Evidence], Finding, int]:
    provider = decision_provider or DeterministicDecisionProvider()
    if decision_provider is None and settings.decision_provider_mode != "deterministic":
        from app.providers.decision import DecisionHttpClient, validate_finding_draft

        client = DecisionHttpClient(settings)
        evidence: list[Evidence] = []
        results: list[tuple[Evidence, dict[str, object]]] = []
        orchestrator = ToolOrchestrator(
            max_calls=min(settings.max_tool_calls, 8),
            timeout_seconds=float(settings.max_investigation_seconds),
        )
        context = ToolContext(workspace_id, session, settings)
        max_rounds = min(max(settings.decision_max_tool_rounds, 1), 8)
        for round_index in range(max_rounds + 1):
            prompt_data = {
                "incident": {
                    "title": title[:400],
                    "labels": {k[:128]: v[:128] for k, v in labels.items()},
                },
                "evidence": [
                    {
                        "id": str(item.id),
                        "tool": item.tool,
                        "provenance": item.provenance,
                        "content": item.content,
                    }
                    for item in evidence
                ],
            }
            prompt = json_dumps(prompt_data)
            decision = await client.decide(settings, prompt)
            if decision.finding is not None:
                if decision.tool_requests:
                    raise ValueError("decision must not request tools and finalize in one turn")
                finding = validate_finding_draft(decision.finding.model_dump(mode="json"), evidence)
                return evidence, finding, len(results)
            if not decision.tool_requests or len(results) >= orchestrator.max_calls:
                raise ValueError("decision provider did not complete within the tool budget")
            if round_index >= max_rounds:
                raise ValueError("decision provider exceeded the tool round limit")
            if len(results) + len(decision.tool_requests) > orchestrator.max_calls:
                raise ValueError("decision provider exceeded the tool call budget")
            for raw_request in decision.tool_requests:
                request = ToolRequest.model_validate(raw_request)
                item, result = await orchestrator.execute(
                    request, context, investigation_id=investigation_id
                )
                evidence.append(item)
                results.append((item, result))
                await record_evidence_event(session, investigation_id, item.id)
        raise ValueError("decision provider exceeded the tool round limit")
    requests = provider.requests(title, labels)
    results = await execute_requests(session, workspace_id, investigation_id, requests, settings)
    evidence = [item for item, _ in results]
    finding = provider.finding(evidence)
    return evidence, finding, len(results)


async def run_investigation(
    session: AsyncSession,
    settings: Settings,
    workspace_id: UUID,
    investigation_id: UUID,
    title: str,
    labels: dict[str, str],
    decision_provider: DecisionProvider | None = None,
) -> tuple[list[Evidence], Finding, int]:
    """Run all model and tool work under one wall-clock investigation deadline."""
    async with asyncio.timeout(settings.max_investigation_seconds):
        return await _run_investigation_with_provider(
            session,
            settings,
            workspace_id,
            investigation_id,
            title,
            labels,
            decision_provider,
        )


def json_dumps(value: object) -> str:
    import json

    # Compact encoding keeps the prompt within its explicit byte budget.
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
