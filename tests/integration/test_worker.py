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
