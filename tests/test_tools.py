import asyncio
from uuid import uuid4

import pytest
from app.config import Settings
from app.tools.registry import TOOLS, ToolContext, ToolOrchestrator
from app.tools.schemas import ToolRequest


class MemorySession:
    def __init__(self) -> None:
        self.items: list[object] = []

    def add(self, item: object) -> None:
        self.items.append(item)

    async def flush(self) -> None:
        return None


@pytest.mark.asyncio
async def test_unconfigured_provider_creates_bounded_unavailable_evidence() -> None:
    session = MemorySession()
    context = ToolContext(uuid4(), session, Settings())  # type: ignore[arg-type]
    orchestrator = ToolOrchestrator(max_calls=2, timeout_seconds=0.1)
    evidence, result = await orchestrator.execute(
        ToolRequest(name="query_metrics", arguments={"labels": {}}),
        context,
        investigation_id=uuid4(),
    )
    assert result == {"available": False, "reason": "prometheus_not_configured"}
    assert evidence.content == result
    assert session.items == [evidence]


@pytest.mark.asyncio
async def test_tool_call_budget_is_enforced() -> None:
    session = MemorySession()
    context = ToolContext(uuid4(), session, Settings())  # type: ignore[arg-type]
    orchestrator = ToolOrchestrator(max_calls=1, timeout_seconds=0.1)
    request = ToolRequest(name="query_metrics", arguments={"labels": {}})
    await orchestrator.execute(request, context, investigation_id=uuid4())
    with pytest.raises(RuntimeError, match="budget exhausted"):
        await orchestrator.execute(request, context, investigation_id=uuid4())


@pytest.mark.asyncio
async def test_tool_timeout_is_recorded_without_leaking_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def slow(_context: ToolContext, _arguments: dict[str, object]) -> dict[str, object]:
        await asyncio.sleep(0.1)
        return {"available": True}

    monkeypatch.setitem(TOOLS, "query_metrics", slow)
    session = MemorySession()
    context = ToolContext(uuid4(), session, Settings())  # type: ignore[arg-type]
    orchestrator = ToolOrchestrator(max_calls=1, timeout_seconds=0.01)
    evidence, result = await orchestrator.execute(
        ToolRequest(name="query_metrics", arguments={"labels": {}}),
        context,
        investigation_id=uuid4(),
    )
    assert result == {"available": False, "reason": "tool_timeout"}
    assert evidence.content == result
