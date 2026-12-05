import asyncio
import socket
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx
import pytest
import uvicorn
from app import main
from app.db import get_session
from app.main import app
from app.models import Investigation, InvestigationEvent
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

PRIMARY = {"Authorization": "Bearer dev-owner-token"}
SECONDARY = {"Authorization": "Bearer dev-secondary-token"}


@dataclass(frozen=True)
class SseFrame:
    event_id: int
    event: str
    data: str


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


async def _next_frame(lines: AsyncIterator[str]) -> SseFrame:
    fields: dict[str, str] = {}
    while True:
        line = await asyncio.wait_for(anext(lines), timeout=3)
        if not line:
            if "id" in fields:
                return SseFrame(int(fields["id"]), fields.get("event", "message"), fields["data"])
            fields.clear()
            continue
        if line.startswith(":"):
            continue
        key, value = line.split(":", 1)
        fields[key] = value.lstrip()


@pytest.fixture
async def loopback_server(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[str]:
    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    original_session_local = main.SessionLocal
    app.dependency_overrides[get_session] = override_session
    main.SessionLocal = session_factory
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    )
    task = asyncio.create_task(server.serve())
    base_url = f"http://127.0.0.1:{port}"
    try:
        async with httpx.AsyncClient(base_url=base_url, timeout=1) as client:
            for _ in range(30):
                try:
                    response = await client.get("/healthz")
                    if response.status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                await asyncio.sleep(0.1)
            else:
                pytest.fail("loopback Uvicorn server did not become ready")
        yield base_url
    finally:
        server.should_exit = True
        await asyncio.wait_for(task, timeout=5)
        main.SessionLocal = original_session_local
        app.dependency_overrides.clear()


async def _add_events(
    session_factory: async_sessionmaker[AsyncSession], investigation_id: str
) -> list[InvestigationEvent]:
    async with session_factory() as session:
        investigation = await session.get(Investigation, investigation_id)
        assert investigation is not None
        session.add_all(
            [
                InvestigationEvent(
                    investigation_id=investigation.id, kind="evidence", data={"sequence": 1}
                ),
                InvestigationEvent(
                    investigation_id=investigation.id, kind="completed", data={"sequence": 2}
                ),
            ]
        )
        await session.commit()
        return list(
            (
                await session.scalars(
                    select(InvestigationEvent)
                    .where(InvestigationEvent.investigation_id == investigation.id)
                    .order_by(InvestigationEvent.id)
                )
            ).all()
        )


async def test_http_sse_reconnect_replays_later_events_once_in_order(
    loopback_server: str,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Exercise StreamingResponse over TCP, including a real client disconnect and reconnect."""
    async with httpx.AsyncClient(base_url=loopback_server, timeout=5) as client:
        created = await client.post("/api/v1/incidents", headers=PRIMARY, json={"title": "stream"})
        assert created.status_code == 201
        started = await client.post(
            f"/api/v1/incidents/{created.json()['id']}/investigations", headers=PRIMARY
        )
        assert started.status_code == 202
        investigation_id = started.json()["id"]

        events_url = f"/api/v1/investigations/{investigation_id}/events"
        async with client.stream("GET", events_url, headers=PRIMARY) as response:
            assert response.status_code == 200
            first = await _next_frame(response.aiter_lines())
        # Leaving the context closes the TCP stream before later events are persisted.

        events = await _add_events(session_factory, investigation_id)
        expected = [event.id for event in events if event.id > first.event_id]
        assert len(expected) == 2

        async with client.stream(
            "GET",
            f"{events_url}?after=0",
            headers={**PRIMARY, "Last-Event-ID": str(first.event_id)},
        ) as response:
            assert response.status_code == 200
            lines = response.aiter_lines()
            replayed = [await _next_frame(lines), await _next_frame(lines)]

        replayed_ids = [frame.event_id for frame in replayed]
        assert replayed_ids == expected
        assert replayed_ids == sorted(replayed_ids)
        assert first.event_id not in replayed_ids
        assert len(replayed_ids) == len(set(replayed_ids))

        malformed = await client.get(events_url, headers={**PRIMARY, "Last-Event-ID": "invalid"})
        negative = await client.get(events_url, headers={**PRIMARY, "Last-Event-ID": "-1"})
        cross_workspace = await client.get(events_url, headers=SECONDARY)
        assert malformed.status_code == negative.status_code == 400
        assert cross_workspace.status_code == 404


async def test_http_investigation_sse_content_is_workspace_isolated(
    loopback_server: str,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    private_marker = "workspace-alpha-stream-private-4d1c9b"
    async with httpx.AsyncClient(base_url=loopback_server, timeout=5) as client:
        incident = await client.post(
            "/api/v1/incidents",
            headers=PRIMARY,
            json={"title": "alpha private stream"},
        )
        assert incident.status_code == 201
        started = await client.post(
            f"/api/v1/incidents/{incident.json()['id']}/investigations",
            headers=PRIMARY,
        )
        assert started.status_code == 202
        investigation_id = started.json()["id"]
        async with session_factory() as session:
            investigation = await session.get(Investigation, investigation_id)
            assert investigation is not None
            session.add(
                InvestigationEvent(
                    investigation_id=investigation.id,
                    kind="evidence",
                    data={"observation": private_marker},
                )
            )
            await session.commit()

        events_url = f"/api/v1/investigations/{investigation_id}/events"
        async with client.stream("GET", events_url, headers=PRIMARY) as response:
            assert response.status_code == 200
            lines = response.aiter_lines()
            owner_frame: SseFrame | None = None
            for _ in range(3):
                owner_frame = await _next_frame(lines)
                if owner_frame.event == "evidence":
                    break
        assert owner_frame is not None
        assert owner_frame.event == "evidence"
        assert private_marker in owner_frame.data

        async with client.stream("GET", events_url, headers=SECONDARY) as response:
            assert response.status_code == 404
            foreign_body = await response.aread()
        assert private_marker.encode() not in foreign_body
