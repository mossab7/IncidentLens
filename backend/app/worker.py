import asyncio
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.chat_service import process_chat_one
from app.config import get_settings
from app.db import SessionLocal
from app.investigation import run_investigation
from app.models import Evidence, Incident, Investigation, InvestigationEvent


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
        try:
            evidence, finding, tool_calls = await run_investigation(
                session,
                get_settings(),
                investigation.workspace_id,
                investigation.id,
                incident.title,
                incident.labels,
            )
        except Exception:
            # A bounded failed result is preferable to leaving a claimed job running forever.
            investigation.status = "failed"
            investigation.completed_at = datetime.now(UTC)
            # Evidence is flushed only after a tool result completes; use it to preserve the
            # completed-call count when a later provider round times out.
            investigation.tool_calls = int(
                await session.scalar(
                    select(func.count(Evidence.id)).where(
                        Evidence.investigation_id == investigation.id,
                        Evidence.workspace_id == investigation.workspace_id,
                    )
                )
                or 0
            )
            session.add(
                InvestigationEvent(
                    investigation_id=investigation.id,
                    kind="failed",
                    data={"reason": "investigation_execution_failed"},
                )
            )
            await session.commit()
            return True
        investigation.finding = finding.model_dump(mode="json")
        investigation.tool_calls = tool_calls
        investigation.status = "completed"
        investigation.completed_at = datetime.now(UTC)
        session.add(
            InvestigationEvent(
                investigation_id=investigation.id,
                kind="completed",
                data={
                    "summary": finding.summary,
                    "evidence_ids": [str(item.id) for item in evidence],
                },
            )
        )
        await session.commit()
        return True


async def main() -> None:
    while True:
        try:
            did_work = await process_one()
            if not did_work:
                did_work = await process_chat_one()
        except SQLAlchemyError:
            # API applies migrations on startup. A restarted worker may beat it to the DB.
            did_work = False
        if not did_work:
            await asyncio.sleep(get_settings().investigation_poll_seconds)


if __name__ == "__main__":
    asyncio.run(main())
