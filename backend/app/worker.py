import asyncio
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.db import SessionLocal
from app.investigation import deterministic_investigation
from app.models import Incident, Investigation, InvestigationEvent


async def process_one() -> bool:
    async with SessionLocal() as session:
        investigation = await session.scalar(
            select(Investigation)
            .where(Investigation.status == "queued")
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if investigation is None:
            return False
        investigation.status = "running"
        session.add(
            InvestigationEvent(
                investigation_id=investigation.id,
                kind="started",
                data={"message": "Deterministic investigation started"},
            )
        )
        await session.commit()
        incident = await session.scalar(
            select(Incident).where(
                Incident.id == investigation.incident_id,
                Incident.workspace_id == investigation.workspace_id,
            )
        )
        if incident is None:
            investigation.status = "failed"
            await session.commit()
            return True
        _, finding = await deterministic_investigation(
            incident.labels, get_settings().max_tool_calls
        )
        investigation.finding = finding
        investigation.tool_calls = 1
        investigation.status = "completed"
        investigation.completed_at = datetime.now(UTC)
        session.add(
            InvestigationEvent(
                investigation_id=investigation.id,
                kind="evidence",
                data={"evidence_ids": ["ev_metrics_1"]},
            )
        )
        session.add(
            InvestigationEvent(
                investigation_id=investigation.id,
                kind="completed",
                data={"summary": finding["summary"]},
            )
        )
        await session.commit()
        return True


async def main() -> None:
    while True:
        try:
            did_work = await process_one()
        except SQLAlchemyError:
            # API applies migrations on startup. A restarted worker may beat it to the DB.
            did_work = False
        if not did_work:
            await asyncio.sleep(get_settings().investigation_poll_seconds)


if __name__ == "__main__":
    asyncio.run(main())
