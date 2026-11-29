from app.models import Incident, Workspace
from sqlalchemy import select


async def test_real_postgres_fixture_inserts_and_reads_incident(session_factory: object) -> None:
    async with session_factory() as session:  # type: ignore[operator]
        workspace = Workspace(slug="fixture-workspace")
        session.add(workspace)
        await session.flush()
        incident = Incident(
            workspace_id=workspace.id,
            title="pgvector fixture smoke",
            severity="warning",
            labels={"service": "test"},
        )
        session.add(incident)
        await session.commit()

    async with session_factory() as session:  # type: ignore[operator]
        restored = await session.scalar(
            select(Incident).where(Incident.title == "pgvector fixture smoke")
        )
        assert restored is not None
        assert restored.workspace_id == workspace.id
