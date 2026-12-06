from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.knowledge.embeddings import configured_embedding
from app.knowledge.retrieval import hybrid_search
from app.models import Evidence, InvestigationEvent
from app.providers.factory import configured_loki, configured_prometheus
from app.providers.http import ProviderError
from app.tools.schemas import KnowledgeInput, LogsInput, MetricsInput, ToolRequest


@dataclass(frozen=True)
class ToolContext:
    workspace_id: UUID
    session: AsyncSession
    settings: Settings


ToolFunction = Callable[[ToolContext, dict[str, Any]], Awaitable[dict[str, object]]]


async def _metrics(context: ToolContext, raw: dict[str, Any]) -> dict[str, object]:
    args = MetricsInput.model_validate(raw)
    provider = configured_prometheus(context.settings)
    if provider is None:
        return {"available": False, "reason": "prometheus_not_configured"}
    try:
        return {"available": True, "observation": await provider.query_metrics(args.labels)}
    except ProviderError as exc:
        return {"available": False, "reason": exc.code}
    except (ValueError, TypeError):
        return {"available": False, "reason": "provider_configuration_invalid"}


async def _logs(context: ToolContext, raw: dict[str, Any]) -> dict[str, object]:
    args = LogsInput.model_validate(raw)
    provider = configured_loki(context.settings)
    if provider is None:
        return {"available": False, "reason": "loki_not_configured"}
    try:
        return {
            "available": True,
            "entries": await provider.query_logs(args.labels, since_seconds=args.since_seconds),
        }
    except ProviderError as exc:
        return {"available": False, "reason": exc.code}
    except (ValueError, TypeError):
        return {"available": False, "reason": "provider_configuration_invalid"}


async def _knowledge(context: ToolContext, raw: dict[str, Any]) -> dict[str, object]:
    args = KnowledgeInput.model_validate(raw)
    try:
        embedding = configured_embedding(context.settings)
        chunks = await hybrid_search(
            context.session,
            context.workspace_id,
            args.query,
            top_k=args.top_k,
            embedding_provider=embedding,
        )
    except ProviderError as exc:
        return {"available": False, "reason": exc.code}
    return {
        "available": True,
        "chunks": [
            {
                "chunk_id": str(chunk.chunk_id),
                "source_id": str(chunk.source_id),
                "title": chunk.title,
                "source_uri": chunk.source_uri,
                "author": chunk.author,
                "license": chunk.license,
                "heading": chunk.heading,
                "content": chunk.content,
                "score": chunk.score,
                "embedding_model": chunk.embedding_model,
                "embedding_version": chunk.embedding_version,
            }
            for chunk in chunks
        ],
    }


TOOLS: dict[str, ToolFunction] = {
    "query_metrics": _metrics,
    "query_logs": _logs,
    "search_knowledge": _knowledge,
}


def _bounded_json(value: dict[str, object], max_bytes: int = 64_000) -> dict[str, object]:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    if len(encoded.encode("utf-8")) > max_bytes:
        return {"available": False, "reason": "tool_output_exceeded_limit"}
    decoded = json.loads(encoded)
    if not isinstance(decoded, dict):
        return {"available": False, "reason": "tool_output_invalid"}
    return decoded


class ToolOrchestrator:
    def __init__(self, *, max_calls: int, timeout_seconds: float) -> None:
        if max_calls < 1 or timeout_seconds <= 0:
            raise ValueError("tool call and timeout budgets must be positive")
        self.max_calls = max_calls
        self.timeout_seconds = timeout_seconds
        self.calls = 0
        self.deadline = time.monotonic() + timeout_seconds

    async def execute(
        self,
        request: ToolRequest,
        context: ToolContext,
        *,
        investigation_id: UUID,
    ) -> tuple[Evidence, dict[str, object]]:
        if request.name not in TOOLS:
            raise ValueError("unknown investigation tool")
        if self.calls >= self.max_calls:
            raise RuntimeError("investigation tool budget exhausted")
        self.calls += 1
        try:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            result = await asyncio.wait_for(
                TOOLS[request.name](context, request.arguments),
                timeout=min(self.timeout_seconds, remaining),
            )
        except TimeoutError:
            result = {"available": False, "reason": "tool_timeout"}
        except (ValueError, TypeError):
            result = {"available": False, "reason": "invalid_tool_arguments"}
        result = _bounded_json(result)
        evidence = Evidence(
            id=uuid4(),
            workspace_id=context.workspace_id,
            investigation_id=investigation_id,
            tool=request.name,
            provenance=(
                str(result.get("reason", "configured provider"))
                if isinstance(result, dict) and result.get("available") is False
                else request.name
            ),
            content=result,
        )
        context.session.add(evidence)
        await context.session.flush()
        return evidence, result


async def record_evidence_event(
    session: AsyncSession, investigation_id: UUID, evidence_id: UUID
) -> None:
    session.add(
        InvestigationEvent(
            investigation_id=investigation_id,
            kind="evidence",
            data={"evidence_ids": [str(evidence_id)]},
        )
    )


async def execute_requests(
    session: AsyncSession,
    workspace_id: UUID,
    investigation_id: UUID,
    requests: list[ToolRequest],
    settings: Settings,
) -> list[tuple[Evidence, dict[str, object]]]:
    orchestrator = ToolOrchestrator(
        max_calls=min(settings.max_tool_calls, 3),
        timeout_seconds=float(settings.max_investigation_seconds),
    )
    context = ToolContext(workspace_id, session, settings)
    results: list[tuple[Evidence, dict[str, object]]] = []
    for request in requests[: orchestrator.max_calls]:
        evidence, result = await orchestrator.execute(
            request, context, investigation_id=investigation_id
        )
        results.append((evidence, result))
        await record_evidence_event(session, investigation_id, evidence.id)
    return results
