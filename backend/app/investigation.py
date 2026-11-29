from datetime import UTC, datetime
from typing import Any, Protocol


class TelemetryProvider(Protocol):
    """Authorized telemetry capability used by the investigation service."""

    name: str

    async def query_metrics(self, labels: dict[str, str]) -> dict[str, Any]: ...


class FakeTelemetryProvider:
    """Demo-only telemetry adapter; its output is normal evidence, never a final finding."""

    name = "query_metrics"

    async def query_metrics(self, labels: dict[str, str]) -> dict[str, Any]:
        service = labels.get("service", "unknown-service")
        return {"service": service, "error_rate": 0.24, "window": "5m", "source": "fake-telemetry"}


async def deterministic_investigation(
    labels: dict[str, str], max_tool_calls: int
) -> tuple[list[dict[str, object]], dict[str, object]]:
    if max_tool_calls < 1:
        raise ValueError("max_tool_calls must be positive")
    tool: TelemetryProvider = FakeTelemetryProvider()
    observation = await tool.query_metrics(labels)
    evidence_id = "ev_metrics_1"
    evidence = {
        "id": evidence_id,
        "tool": tool.name,
        "captured_at": datetime.now(UTC).isoformat(),
        "provenance": observation["source"],
        "content": observation,
    }
    finding: dict[str, object] = {
        "schema_version": "finding.v1",
        "summary": "Elevated error rate observed; cause remains unconfirmed.",
        "status": "completed",
        "observed_facts": [
            {
                "statement": "Error rate was 24% in the five-minute observation window.",
                "evidence_ids": [evidence_id],
            }
        ],
        "hypotheses": [
            {
                "id": "hyp_error_spike",
                "statement": "The service is experiencing an error spike.",
                "confidence": "medium",
                "state": "supported",
                "supporting_evidence_ids": [evidence_id],
                "contradicting_evidence_ids": [],
            }
        ],
        "unknowns": ["No log or dependency evidence has yet been collected."],
        "recommended_actions": [
            {
                "action": "Inspect recent application errors and deployment changes.",
                "rationale_evidence_ids": [evidence_id],
                "advisory": True,
            }
        ],
        "evidence": [evidence],
    }
    return [evidence], finding
