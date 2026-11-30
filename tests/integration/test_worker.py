import asyncio

from app.models import Evidence, Incident, Investigation, InvestigationEvent, Workspace
from app.worker import process_one
from pytest import MonkeyPatch
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


async def test_worker_claims_once_then_recovers_queue(
    session_factory: async_sessionmaker[AsyncSession], monkeypatch: MonkeyPatch
) -> None:
    """A second worker sees no work after the first commits its durable claim/result."""
    from app import worker

    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    async with session_factory() as session:
        workspace = Workspace(slug="worker")
        session.add(workspace)
        await session.flush()
        incident = Incident(workspace_id=workspace.id, title="worker")
        session.add(incident)
        await session.flush()
        investigation = Investigation(workspace_id=workspace.id, incident_id=incident.id)
        session.add(investigation)
        await session.commit()

    assert await process_one() is True
    assert await process_one() is False
    async with session_factory() as session:
        result = await session.scalar(
            select(Investigation).where(Investigation.id == investigation.id)
        )
        assert result is not None
        assert result.status == "completed"
        assert result.tool_calls == 3
        evidence = list(
            (
                await session.scalars(
                    select(Evidence).where(
                        Evidence.investigation_id == investigation.id,
                        Evidence.workspace_id == workspace.id,
                    )
                )
            ).all()
        )
        assert len(evidence) == 3
        evidence_ids = {str(item.id) for item in evidence}
        events = list(
            (
                await session.scalars(
                    select(InvestigationEvent).where(
                        InvestigationEvent.investigation_id == investigation.id,
                        InvestigationEvent.kind == "evidence",
                    )
                )
            ).all()
        )
        event_evidence_ids = {
            evidence_id for event in events for evidence_id in event.data.get("evidence_ids", [])
        }
        assert event_evidence_ids == evidence_ids
        assert {item["id"] for item in result.finding["evidence"]} == evidence_ids


async def test_competing_workers_claim_one_investigation(
    session_factory: async_sessionmaker[AsyncSession], monkeypatch: MonkeyPatch
) -> None:
    from app import worker

    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    async with session_factory() as session:
        workspace = Workspace(slug="competing-workers")
        session.add(workspace)
        await session.flush()
        incident = Incident(workspace_id=workspace.id, title="contended")
        session.add(incident)
        await session.flush()
        investigation = Investigation(workspace_id=workspace.id, incident_id=incident.id)
        session.add(investigation)
        await session.commit()

    results = await asyncio.gather(process_one(), process_one())
    assert sorted(results) == [False, True]
    async with session_factory() as session:
        restored = await session.get(Investigation, investigation.id)
        assert restored is not None
        assert restored.status == "completed"
        assert restored.tool_calls == 3


async def test_worker_fails_workspace_mismatched_investigation(
    session_factory: async_sessionmaker[AsyncSession], monkeypatch: MonkeyPatch
) -> None:
    from app import worker

    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    async with session_factory() as session:
        left, right = Workspace(slug="left"), Workspace(slug="right")
        session.add_all([left, right])
        await session.flush()
        incident = Incident(workspace_id=left.id, title="wrong workspace")
        session.add(incident)
        await session.flush()
        investigation = Investigation(workspace_id=right.id, incident_id=incident.id)
        session.add(investigation)
        await session.commit()

    assert await process_one() is True
    async with session_factory() as session:
        result = await session.get(Investigation, investigation.id)
        assert result is not None
        assert result.status == "failed"


async def test_configured_decision_mode_persists_validated_finding(
    session_factory: async_sessionmaker[AsyncSession], monkeypatch: MonkeyPatch
) -> None:
    import json

    from app import worker
    from app.config import Settings
    from app.providers.decision import DecisionHttpClient, DecisionOutput

    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    monkeypatch.setattr(
        worker,
        "get_settings",
        lambda: Settings(
            decision_provider_mode="openai_compatible",
            decision_endpoint_url="https://llm.example.test",
            decision_model="integration-model",
        ),
    )

    async def fake_decide(_: DecisionHttpClient, __: Settings, prompt: str) -> DecisionOutput:
        context = json.loads(prompt)
        if not context["evidence"]:
            return DecisionOutput(
                tool_requests=[{"name": "query_metrics", "arguments": {"labels": {}}}],
                finding=None,
            )
        evidence_id = context["evidence"][0]["id"]
        return DecisionOutput(
            tool_requests=[],
            finding={
                "summary": "Metrics evidence was collected; cause remains unconfirmed.",
                "status": "inconclusive",
                "observed_facts": [
                    {
                        "statement": "A bounded metric query completed.",
                        "evidence_ids": [evidence_id],
                    }
                ],
                "hypotheses": [],
                "unknowns": ["The root cause is not established."],
                "recommended_actions": [],
            },
        )

    monkeypatch.setattr(DecisionHttpClient, "decide", fake_decide)
    async with session_factory() as session:
        workspace = Workspace(slug="llm-worker")
        session.add(workspace)
        await session.flush()
        incident = Incident(workspace_id=workspace.id, title="configured decision")
        session.add(incident)
        await session.flush()
        investigation = Investigation(workspace_id=workspace.id, incident_id=incident.id)
        session.add(investigation)
        await session.commit()

    assert await process_one() is True
    async with session_factory() as session:
        result = await session.get(Investigation, investigation.id)
        assert result is not None and result.status == "completed"
        assert result.tool_calls == 1
        assert result.finding["summary"].startswith("Metrics evidence")
        evidence = list(
            (
                await session.scalars(
                    select(Evidence).where(Evidence.investigation_id == investigation.id)
                )
            ).all()
        )
        assert len(evidence) == 1
        assert result.finding["evidence"][0]["id"] == str(evidence[0].id)


async def test_configured_decision_failure_does_not_fall_back(
    session_factory: async_sessionmaker[AsyncSession], monkeypatch: MonkeyPatch
) -> None:
    from app import worker
    from app.config import Settings
    from app.providers.decision import DecisionHttpClient
    from app.providers.http import ProviderError

    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    monkeypatch.setattr(
        worker,
        "get_settings",
        lambda: Settings(
            decision_provider_mode="openai_compatible",
            decision_endpoint_url="https://llm.example.test",
            decision_model="integration-model",
        ),
    )

    async def fail_decide(_: DecisionHttpClient, __: Settings, ___: str) -> None:
        raise ProviderError("upstream_error", "Configured model is unavailable")

    monkeypatch.setattr(DecisionHttpClient, "decide", fail_decide)
    async with session_factory() as session:
        workspace = Workspace(slug="llm-failure")
        session.add(workspace)
        await session.flush()
        incident = Incident(workspace_id=workspace.id, title="configured decision failure")
        session.add(incident)
        await session.flush()
        investigation = Investigation(workspace_id=workspace.id, incident_id=incident.id)
        session.add(investigation)
        await session.commit()

    assert await process_one() is True
    async with session_factory() as session:
        result = await session.get(Investigation, investigation.id)
        assert result is not None and result.status == "failed"
        assert result.finding is None
        assert result.tool_calls == 0


async def test_slow_decision_provider_hits_investigation_deadline(
    session_factory: async_sessionmaker[AsyncSession], monkeypatch: MonkeyPatch
) -> None:
    import asyncio

    from app import worker
    from app.config import Settings
    from app.providers.decision import DecisionHttpClient

    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    monkeypatch.setattr(
        worker,
        "get_settings",
        lambda: Settings(
            decision_provider_mode="openai_compatible",
            decision_endpoint_url="https://llm.example.test",
            decision_model="integration-model",
            max_investigation_seconds=0.05,
        ),
    )

    async def wait_forever(_: DecisionHttpClient, __: Settings, ___: str) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr(DecisionHttpClient, "decide", wait_forever)
    async with session_factory() as session:
        workspace = Workspace(slug="llm-timeout")
        session.add(workspace)
        await session.flush()
        incident = Incident(workspace_id=workspace.id, title="slow configured decision")
        session.add(incident)
        await session.flush()
        investigation = Investigation(workspace_id=workspace.id, incident_id=incident.id)
        session.add(investigation)
        await session.commit()

    assert await process_one() is True
    async with session_factory() as session:
        result = await session.get(Investigation, investigation.id)
        assert result is not None and result.status == "failed"
        assert result.finding is None
        assert result.tool_calls == 0
        events = list(
            (
                await session.scalars(
                    select(InvestigationEvent).where(
                        InvestigationEvent.investigation_id == investigation.id
                    )
                )
            ).all()
        )
        failed = [event for event in events if event.kind == "failed"]
        assert len(failed) == 1
        assert failed[0].data == {"reason": "investigation_execution_failed"}


async def test_decision_rounds_share_one_cumulative_investigation_deadline(
    session_factory: async_sessionmaker[AsyncSession], monkeypatch: MonkeyPatch
) -> None:
    from time import monotonic
    from uuid import UUID

    from app import worker
    from app.config import Settings
    from app.providers.decision import DecisionHttpClient, DecisionOutput
    from app.tools.registry import ToolContext, ToolOrchestrator
    from app.tools.schemas import ToolRequest

    deadline_seconds = 3
    phase_delay_seconds = 1.1
    first_decision_elapsed: list[float] = []
    tool_elapsed: list[float] = []
    second_decision_started = asyncio.Event()
    second_decision_cancelled = asyncio.Event()
    decision_calls = 0

    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    settings = Settings(
        decision_provider_mode="openai_compatible",
        decision_endpoint_url="https://llm.example.test",
        decision_model="integration-model",
        max_investigation_seconds=deadline_seconds,
    )
    monkeypatch.setattr(worker, "get_settings", lambda: settings)

    async def decide(_: DecisionHttpClient, __: Settings, ___: str) -> DecisionOutput:
        nonlocal decision_calls
        decision_calls += 1
        if decision_calls == 1:
            started = monotonic()
            await asyncio.sleep(phase_delay_seconds)
            first_decision_elapsed.append(monotonic() - started)
            return DecisionOutput(
                tool_requests=[{"name": "query_metrics", "arguments": {"labels": {}}}],
                finding=None,
            )

        second_decision_started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            second_decision_cancelled.set()
            raise
        raise AssertionError("the second decision should be cancelled by the overall deadline")

    original_execute = ToolOrchestrator.execute

    async def execute_one_slow_tool(
        orchestrator: ToolOrchestrator,
        request: ToolRequest,
        context: ToolContext,
        *,
        investigation_id: UUID,
    ) -> tuple[Evidence, dict[str, object]]:
        started = monotonic()
        result = await original_execute(
            orchestrator,
            request,
            context,
            investigation_id=investigation_id,
        )
        await asyncio.sleep(phase_delay_seconds)
        tool_elapsed.append(monotonic() - started)
        return result

    monkeypatch.setattr(DecisionHttpClient, "decide", decide)
    monkeypatch.setattr(ToolOrchestrator, "execute", execute_one_slow_tool)
    async with session_factory() as session:
        workspace = Workspace(slug="llm-cumulative-timeout")
        session.add(workspace)
        await session.flush()
        incident = Incident(workspace_id=workspace.id, title="multiple slow decision rounds")
        session.add(incident)
        await session.flush()
        investigation = Investigation(workspace_id=workspace.id, incident_id=incident.id)
        session.add(investigation)
        await session.commit()

    started = monotonic()
    assert await asyncio.wait_for(worker.process_one(), timeout=deadline_seconds + 2) is True
    elapsed = monotonic() - started

    assert decision_calls == 2
    assert second_decision_started.is_set()
    assert second_decision_cancelled.is_set()
    assert len(first_decision_elapsed) == 1
    assert len(tool_elapsed) == 1
    assert first_decision_elapsed[0] < deadline_seconds
    assert tool_elapsed[0] < deadline_seconds
    assert elapsed >= deadline_seconds
    assert elapsed < deadline_seconds + 2

    async with session_factory() as session:
        result = await session.get(Investigation, investigation.id)
        assert result is not None and result.status == "failed"
        assert result.completed_at is not None
        assert result.finding is None
        assert result.tool_calls == 1

        evidence = list(
            (
                await session.scalars(
                    select(Evidence).where(
                        Evidence.investigation_id == investigation.id,
                        Evidence.workspace_id == workspace.id,
                    )
                )
            ).all()
        )
        assert len(evidence) == 1
        events = list(
            (
                await session.scalars(
                    select(InvestigationEvent).where(
                        InvestigationEvent.investigation_id == investigation.id
                    )
                )
            ).all()
        )
        assert not any(event.kind == "completed" for event in events)
        failed = [event for event in events if event.kind == "failed"]
        assert len(failed) == 1
        assert failed[0].data == {"reason": "investigation_execution_failed"}
        evidence_events = [event for event in events if event.kind == "evidence"]
        assert len(evidence_events) == 1
        assert evidence_events[0].data == {"evidence_ids": [str(evidence[0].id)]}
