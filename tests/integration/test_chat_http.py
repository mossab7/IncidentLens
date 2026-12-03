import asyncio
import json
import socket
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
import uvicorn
from app import chat_api, chat_service, main
from app.config import Settings
from app.db import get_session
from app.main import app
from app.models import ChatEvent, ChatTurn, Evidence, Investigation, Workspace
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

PRIMARY = {"Authorization": "Bearer dev-owner-token"}
SECONDARY = {"Authorization": "Bearer dev-secondary-token"}


@dataclass(frozen=True)
class Frame:
    id: int
    kind: str
    data: dict[str, object]


async def next_frame(lines: AsyncIterator[str]) -> Frame:
    fields: dict[str, str] = {}
    while True:
        line = await asyncio.wait_for(anext(lines), timeout=4)
        if not line:
            if "id" in fields:
                return Frame(int(fields["id"]), fields["event"], json.loads(fields["data"]))
            fields.clear()
            continue
        if line.startswith(":"):
            continue
        key, value = line.split(":", 1)
        fields[key] = value.lstrip()


@pytest.fixture
async def chat_loopback(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[str]:
    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    originals = (main.SessionLocal, chat_api.SessionLocal, chat_service.SessionLocal)
    main.SessionLocal = chat_api.SessionLocal = chat_service.SessionLocal = session_factory
    app.dependency_overrides[get_session] = override_session
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = int(listener.getsockname()[1])
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    )
    task = asyncio.create_task(server.serve())
    base = f"http://127.0.0.1:{port}"
    try:
        async with httpx.AsyncClient(base_url=base, timeout=1) as client:
            for _ in range(40):
                try:
                    if (await client.get("/healthz")).status_code == 200:
                        break
                except httpx.ConnectError:
                    await asyncio.sleep(0.05)
            else:
                pytest.fail("chat loopback server did not start")
        yield base
    finally:
        server.should_exit = True
        await asyncio.wait_for(task, timeout=5)
        main.SessionLocal, chat_api.SessionLocal, chat_service.SessionLocal = originals
        app.dependency_overrides.clear()


async def setup_investigation(client: httpx.AsyncClient) -> tuple[str, str]:
    incident = await client.post(
        "/api/v1/incidents", headers=PRIMARY, json={"title": "chat stream incident"}
    )
    assert incident.status_code == 201
    started = await client.post(
        f"/api/v1/incidents/{incident.json()['id']}/investigations", headers=PRIMARY
    )
    assert started.status_code == 202
    return incident.json()["id"], started.json()["id"]


async def test_chat_idempotency_limits_auth_and_workspace_isolation(
    api_client: httpx.AsyncClient,
) -> None:
    _, investigation_id = await setup_investigation(api_client)
    path = f"/api/v1/investigations/{investigation_id}/chat/turns"
    body = {"client_turn_id": "stable-turn-1", "message": "What is known?"}
    assert (await api_client.post(path, json=body)).status_code == 401
    first = await api_client.post(path, headers=PRIMARY, json=body)
    duplicate = await api_client.post(path, headers=PRIMARY, json=body)
    assert first.status_code == duplicate.status_code == 202
    assert first.json()["id"] == duplicate.json()["id"]
    turn_id = first.json()["id"]
    simultaneous = await asyncio.gather(
        *[
            api_client.post(path, headers=PRIMARY, json={**body, "client_turn_id": "racing-id"})
            for _ in range(4)
        ]
    )
    assert all(response.status_code == 202 for response in simultaneous)
    assert len({response.json()["id"] for response in simultaneous}) == 1
    conflict = await api_client.post(path, headers=PRIMARY, json={**body, "message": "different"})
    assert conflict.status_code == 409
    hidden = await api_client.post(path, headers=SECONDARY, json=body)
    assert hidden.status_code == 404
    assert (
        await api_client.get(
            f"/api/v1/investigations/{investigation_id}/chat/turns/{turn_id}/events"
        )
    ).status_code == 401
    oversized = await api_client.post(
        path,
        headers=PRIMARY,
        json={"client_turn_id": "oversize", "message": "🙂" * 1001},
    )
    assert oversized.status_code == 422
    event_path = f"/api/v1/investigations/{investigation_id}/chat/turns/{turn_id}/events"
    assert (
        await api_client.get(event_path, headers=PRIMARY | {"Last-Event-ID": "-1"})
    ).status_code == 400
    assert (
        await api_client.get(event_path, headers=PRIMARY | {"Last-Event-ID": "+1"})
    ).status_code == 400
    assert (
        await api_client.get(event_path, headers=PRIMARY | {"Last-Event-ID": "2147483648"})
    ).status_code == 400
    assert (await api_client.get(event_path, headers=SECONDARY)).status_code == 404


async def test_deterministic_chat_http_cites_available_persisted_evidence_only(
    chat_loopback: str,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_service, "SessionLocal", session_factory)
    async with httpx.AsyncClient(base_url=chat_loopback, timeout=5) as client:
        _, investigation_id = await setup_investigation(client)
        unavailable_id = uuid4()
        available_id = uuid4()
        now = datetime.now(UTC)
        async with session_factory() as session:
            investigation = await session.scalar(
                select(Investigation).where(Investigation.id == investigation_id)
            )
            workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
            assert investigation is not None and workspace is not None
            session.add_all(
                [
                    Evidence(
                        id=unavailable_id,
                        investigation_id=investigation.id,
                        workspace_id=workspace.id,
                        tool="query_metrics",
                        provenance="prometheus_not_configured",
                        content={"available": False, "reason": "prometheus_not_configured"},
                        captured_at=now - timedelta(seconds=1),
                    ),
                    Evidence(
                        id=available_id,
                        investigation_id=investigation.id,
                        workspace_id=workspace.id,
                        tool="search_knowledge",
                        provenance="search_knowledge",
                        content={
                            "available": True,
                            "chunks": [{"content": "Authorized long runbook evidence."}],
                        },
                        captured_at=now,
                    ),
                ]
            )
            investigation.finding = {"summary": "The runbook contains relevant evidence."}
            await session.commit()

        accepted = await client.post(
            f"/api/v1/investigations/{investigation_id}/chat/turns",
            headers=PRIMARY,
            json={"client_turn_id": str(uuid4()), "message": "What supports the finding?"},
        )
        assert accepted.status_code == 202
        assert await chat_service.process_chat_one() is True

        async with session_factory() as session:
            turn = await session.scalar(
                select(ChatTurn).where(ChatTurn.id == accepted.json()["id"])
            )
        assert turn is not None and turn.status == "completed"
        assert turn.evidence_ids == [str(available_id)]
        assert turn.assistant_text is not None
        assert f"[evidence:{available_id}]" in turn.assistant_text
        assert str(unavailable_id) not in turn.assistant_text

        detail = await client.get(
            f"/api/v1/investigations/{investigation_id}/chat/evidence/{available_id}",
            headers=PRIMARY,
        )
        assert detail.status_code == 200
        assert detail.json()["content"]["available"] is True
        assert (
            detail.json()["content"]["chunks"][0]["content"] == "Authorized long runbook evidence."
        )


async def test_simultaneous_first_auth_creates_one_workspace(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    responses = await asyncio.gather(
        *[api_client.get("/api/v1/incidents", headers=PRIMARY) for _ in range(8)]
    )
    assert all(response.status_code == 200 for response in responses)
    async with session_factory() as session:
        count = await session.scalar(
            select(func.count(Workspace.id)).where(Workspace.slug == "demo")
        )
    assert count == 1


async def test_tcp_stream_disconnect_reconnect_replays_only_later_chat_events(
    chat_loopback: str,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_service, "SessionLocal", session_factory)
    private_marker = "tenant-alpha-chat-citation-marker-9c2f"
    async with httpx.AsyncClient(base_url=chat_loopback, timeout=5) as client:
        _, investigation_id = await setup_investigation(client)
        async with session_factory() as session:
            investigation = await session.scalar(
                select(Investigation).where(Investigation.id == investigation_id)
            )
            workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
            assert investigation is not None and workspace is not None
            evidence = Evidence(
                investigation_id=investigation.id,
                workspace_id=workspace.id,
                tool="query_logs",
                provenance="demo logs",
                content={"available": True, "observation": private_marker},
            )
            session.add(evidence)
            await session.flush()
            investigation.finding = {
                "summary": "Latency increased.",
                "evidence": [{"id": str(evidence.id)}],
            }
            await session.commit()
        accepted = await client.post(
            f"/api/v1/investigations/{investigation_id}/chat/turns",
            headers=PRIMARY,
            json={"client_turn_id": str(uuid4()), "message": "Why is latency high?"},
        )
        assert accepted.status_code == 202
        turn_id = accepted.json()["id"]
        work = asyncio.create_task(chat_service.process_chat_one())
        events_url = f"/api/v1/investigations/{investigation_id}/chat/turns/{turn_id}/events"
        async with client.stream("GET", events_url, headers=PRIMARY) as response:
            assert response.status_code == 200
            lines = response.aiter_lines()
            received = [await next_frame(lines), await next_frame(lines)]
            assert received[0].kind == "queued"
            assert received[1].kind == "delta"
        assert await asyncio.wait_for(work, timeout=5) is True
        cursor = received[-1].id
        async with client.stream(
            "GET", events_url, headers=PRIMARY | {"Last-Event-ID": str(cursor)}
        ) as response:
            assert response.status_code == 200
            lines = response.aiter_lines()
            replayed: list[Frame] = []
            while not replayed or replayed[-1].kind not in {"completed", "failed"}:
                replayed.append(await next_frame(lines))
        ids = [frame.id for frame in replayed]
        assert ids == sorted(ids) and len(ids) == len(set(ids))
        assert all(event_id > cursor for event_id in ids)
        assert [frame.kind for frame in replayed][-1] == "completed"
        assert "[evidence:" in str(replayed[-1].data["text"])
        malformed = await client.get(events_url, headers=PRIMARY | {"Last-Event-ID": "NaN"})
        assert malformed.status_code == 400
        async with session_factory() as session:
            stored_events = list(
                (
                    await session.scalars(
                        select(ChatEvent).where(ChatEvent.turn_id == turn_id).order_by(ChatEvent.id)
                    )
                ).all()
            )
            stored_turn = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        assert stored_turn is not None and stored_turn.status == "completed"
        assert [event.id for event in stored_events] == sorted(event.id for event in stored_events)
        assert len(stored_turn.evidence_ids) == 1
        evidence_id = stored_turn.evidence_ids[0]
        citation = f"[evidence:{evidence_id}]"
        answer = str(replayed[-1].data["text"])
        assert citation in answer
        assert private_marker not in answer
        evidence_path = f"/api/v1/investigations/{investigation_id}/chat/evidence/{evidence_id}"
        evidence_response = await client.get(evidence_path, headers=PRIMARY)
        hidden_evidence = await client.get(evidence_path, headers=SECONDARY)
        assert evidence_response.status_code == 200
        assert evidence_response.json()["id"] == evidence_id
        assert evidence_response.json()["content"]["observation"] == private_marker
        assert hidden_evidence.status_code == 404
        assert private_marker not in hidden_evidence.text
        assert citation not in hidden_evidence.text

        async with client.stream("GET", events_url, headers=SECONDARY) as foreign_stream:
            assert foreign_stream.status_code == 404
            foreign_stream_body = await foreign_stream.aread()
        assert private_marker.encode() not in foreign_stream_body
        assert citation.encode() not in foreign_stream_body


async def test_invalid_citation_is_never_exposed_over_http_or_replay(
    chat_loopback: str,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_service, "SessionLocal", session_factory)

    class InvalidResponder:
        def __init__(self, chunk_delay_seconds: float = 0.2) -> None:
            del chunk_delay_seconds

        async def stream(self, context: str, message: str) -> AsyncIterator[str]:
            del context, message
            yield "Unsupported root cause "
            yield "[evidence:not-authorized]"

    monkeypatch.setattr(chat_service, "DeterministicChatResponder", InvalidResponder)
    async with httpx.AsyncClient(base_url=chat_loopback, timeout=5) as client:
        _, investigation_id = await setup_investigation(client)
        accepted = await client.post(
            f"/api/v1/investigations/{investigation_id}/chat/turns",
            headers=PRIMARY,
            json={"client_turn_id": str(uuid4()), "message": "What caused it?"},
        )
        assert accepted.status_code == 202
        turn_id = accepted.json()["id"]
        events_url = f"/api/v1/investigations/{investigation_id}/chat/turns/{turn_id}/events"
        async with client.stream("GET", events_url, headers=PRIMARY) as response:
            assert response.status_code == 200
            lines = response.aiter_lines()
            assert (await next_frame(lines)).kind == "queued"
            work = asyncio.create_task(chat_service.process_chat_one())
            terminal = await next_frame(lines)
            assert terminal.kind == "failed"
            assert terminal.data["code"] == "invalid_citation"
        assert await asyncio.wait_for(work, timeout=5) is True

        async with client.stream("GET", events_url, headers=PRIMARY) as response:
            assert response.status_code == 200
            lines = response.aiter_lines()
            replayed = [await next_frame(lines)]
            assert replayed[0].kind == "queued"
            replayed.append(await next_frame(lines))
            assert replayed[-1].kind == "failed"
        assert [frame.kind for frame in replayed] == ["queued", "failed"]
        assert "Unsupported root cause" not in json.dumps([frame.data for frame in replayed])
        async with session_factory() as session:
            persisted = list(
                (
                    await session.scalars(
                        select(ChatEvent).where(ChatEvent.turn_id == turn_id).order_by(ChatEvent.id)
                    )
                ).all()
            )
        assert [event.kind for event in persisted] == ["queued", "failed"]


async def test_worker_restart_reclaims_expired_running_turn_without_duplicate_terminal_events(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_service, "SessionLocal", session_factory)
    _, investigation_id = await setup_investigation(api_client)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "recover-stale-worker", "message": "Summarize."},
    )
    assert accepted.status_code == 202
    turn_id = accepted.json()["id"]
    async with session_factory() as session:
        crashed_turn = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        assert crashed_turn is not None
        crashed_turn.status = "running"
        crashed_turn.started_at = datetime.now(UTC) - timedelta(hours=1)
        await session.commit()

    class CountingResponder:
        calls = 0

        def __init__(self, chunk_delay_seconds: float = 0.2) -> None:
            del chunk_delay_seconds

        async def stream(self, context: str, message: str) -> AsyncIterator[str]:
            del context, message
            type(self).calls += 1
            yield "Evidence is insufficient to support a conclusion."

    monkeypatch.setattr(chat_service, "DeterministicChatResponder", CountingResponder)
    assert await chat_service.process_chat_one() is True
    assert await chat_service.process_chat_one() is False
    async with session_factory() as session:
        recovered = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        events = list(
            (
                await session.scalars(
                    select(ChatEvent).where(ChatEvent.turn_id == turn_id).order_by(ChatEvent.id)
                )
            ).all()
        )
    assert recovered is not None and recovered.status == "completed"
    assert CountingResponder.calls == 1
    assert [event.kind for event in events] == ["queued", "delta", "completed"]
    assert sum(event.kind in {"completed", "failed"} for event in events) == 1


async def test_two_workers_claim_one_chat_turn_once(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_service, "SessionLocal", session_factory)
    _, investigation_id = await setup_investigation(api_client)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "single-claim", "message": "Summarize."},
    )
    assert accepted.status_code == 202
    results = await asyncio.gather(chat_service.process_chat_one(), chat_service.process_chat_one())
    assert sorted(results) == [False, True]
    async with session_factory() as session:
        turn = await session.scalar(select(ChatTurn).where(ChatTurn.id == accepted.json()["id"]))
        events = list(
            (
                await session.scalars(
                    select(ChatEvent)
                    .where(ChatEvent.turn_id == accepted.json()["id"])
                    .order_by(ChatEvent.id)
                )
            ).all()
        )
    assert turn is not None and turn.status == "completed"
    assert turn.evidence_ids == []
    assert turn.assistant_text is not None and "insufficient" in turn.assistant_text.lower()
    assert sum(event.kind == "completed" for event in events) == 1


async def test_chat_provider_timeout_and_cancellation_are_persisted_failures(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_service, "SessionLocal", session_factory)

    class SlowResponder:
        def __init__(self, chunk_delay_seconds: float = 0.2) -> None:
            del chunk_delay_seconds

        async def stream(self, context: str, message: str) -> AsyncIterator[str]:
            del context, message
            await asyncio.sleep(1)
            yield "late"

    monkeypatch.setattr(chat_service, "DeterministicChatResponder", SlowResponder)
    monkeypatch.setattr(
        chat_service,
        "get_settings",
        lambda: Settings(chat_timeout_seconds=0.1, chat_max_output_bytes=8),
    )
    _, investigation_id = await setup_investigation(api_client)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "timeout-turn", "message": "slow"},
    )
    assert accepted.status_code == 202
    assert await chat_service.process_chat_one() is True
    async with session_factory() as session:
        timed_out = await session.scalar(
            select(ChatTurn).where(ChatTurn.id == accepted.json()["id"])
        )
        assert timed_out is not None and timed_out.failure_code == "timeout"

    class OversizedResponder:
        def __init__(self, chunk_delay_seconds: float = 0.2) -> None:
            del chunk_delay_seconds

        async def stream(self, context: str, message: str) -> AsyncIterator[str]:
            del context, message
            yield "x" * 20

    monkeypatch.setattr(chat_service, "DeterministicChatResponder", OversizedResponder)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "oversized-turn", "message": "large"},
    )
    assert accepted.status_code == 202
    assert await chat_service.process_chat_one() is True
    async with session_factory() as session:
        oversized = await session.scalar(
            select(ChatTurn).where(ChatTurn.id == accepted.json()["id"])
        )
    assert oversized is not None and oversized.failure_code == "output_too_large"

    class UncitedConclusionResponder:
        def __init__(self, chunk_delay_seconds: float = 0.2) -> None:
            del chunk_delay_seconds

        async def stream(self, context: str, message: str) -> AsyncIterator[str]:
            del context, message
            yield "Queue pressure caused the outage."

    monkeypatch.setattr(
        chat_service,
        "get_settings",
        lambda: Settings(chat_timeout_seconds=0.1, chat_max_output_bytes=128),
    )
    monkeypatch.setattr(chat_service, "DeterministicChatResponder", UncitedConclusionResponder)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "uncited-conclusion-turn", "message": "cause?"},
    )
    assert accepted.status_code == 202
    assert await chat_service.process_chat_one() is True
    async with session_factory() as session:
        uncited = await session.scalar(select(ChatTurn).where(ChatTurn.id == accepted.json()["id"]))
    assert uncited is not None and uncited.failure_code == "invalid_citation"

    class InvalidCitationResponder:
        def __init__(self, chunk_delay_seconds: float = 0.2) -> None:
            del chunk_delay_seconds

        async def stream(self, context: str, message: str) -> AsyncIterator[str]:
            del context, message
            yield "Unsupported [evidence:not-loaded]"

    monkeypatch.setattr(
        chat_service,
        "get_settings",
        lambda: Settings(chat_timeout_seconds=0.1, chat_max_output_bytes=128),
    )
    monkeypatch.setattr(chat_service, "DeterministicChatResponder", InvalidCitationResponder)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "invalid-citation-turn", "message": "cite"},
    )
    assert accepted.status_code == 202
    assert await chat_service.process_chat_one() is True
    async with session_factory() as session:
        invalid_citation = await session.scalar(
            select(ChatTurn).where(ChatTurn.id == accepted.json()["id"])
        )
    assert invalid_citation is not None and invalid_citation.failure_code == "invalid_citation"

    responder_started = asyncio.Event()
    responder_release = asyncio.Event()

    class BlockingResponder:
        def __init__(self, chunk_delay_seconds: float = 0.2) -> None:
            del chunk_delay_seconds

        async def stream(self, context: str, message: str) -> AsyncIterator[str]:
            del context, message
            responder_started.set()
            await responder_release.wait()
            yield "late"

    monkeypatch.setattr(chat_service, "DeterministicChatResponder", BlockingResponder)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "cancel-turn", "message": "cancel"},
    )
    task = asyncio.create_task(chat_service.process_chat_one())
    await asyncio.wait_for(responder_started.wait(), timeout=3)
    task.cancel()
    assert await asyncio.wait_for(task, timeout=2) is True
    async with session_factory() as session:
        cancelled = await session.scalar(
            select(ChatTurn).where(ChatTurn.id == accepted.json()["id"])
        )
    assert cancelled is not None and cancelled.failure_code == "cancelled"


@pytest.mark.integration
async def test_chat_cancellation_during_setup_session_exit_is_persisted(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, investigation_id = await setup_investigation(api_client)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "cancel-during-setup", "message": "cancel before responder"},
    )
    assert accepted.status_code == 202
    turn_id = accepted.json()["id"]

    setup_exit_started = asyncio.Event()
    release_setup_exit = asyncio.Event()
    session_count = 0

    class GatedSessionContext:
        def __init__(self, gate_exit: bool) -> None:
            self._context = session_factory()
            self._gate_exit = gate_exit

        async def __aenter__(self) -> "GatedSessionContext":
            return await self._context.__aenter__()

        async def __aexit__(self, exc_type, exc, traceback) -> bool | None:
            if self._gate_exit:
                setup_exit_started.set()
                try:
                    await release_setup_exit.wait()
                except asyncio.CancelledError as cancelled:
                    await self._context.__aexit__(
                        type(cancelled), cancelled, cancelled.__traceback__
                    )
                    raise
            return await self._context.__aexit__(exc_type, exc, traceback)

    def controlled_session_local() -> GatedSessionContext:
        nonlocal session_count
        session_count += 1
        return GatedSessionContext(gate_exit=session_count == 2)

    monkeypatch.setattr(chat_service, "SessionLocal", controlled_session_local)
    worker = asyncio.create_task(chat_service.process_chat_one())
    await asyncio.wait_for(setup_exit_started.wait(), timeout=3)
    async with session_factory() as session:
        running = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
    assert running is not None and running.status == "running"

    worker.cancel()
    assert await asyncio.wait_for(worker, timeout=3) is True
    async with session_factory() as session:
        cancelled = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        events = list(
            (
                await session.scalars(
                    select(ChatEvent).where(ChatEvent.turn_id == turn_id).order_by(ChatEvent.id)
                )
            ).all()
        )
    assert cancelled is not None
    assert cancelled.status == "failed"
    assert cancelled.failure_code == "cancelled"
    assert cancelled.assistant_text is None
    assert cancelled.evidence_ids == []
    assert [event.kind for event in events] == ["queued", "failed"]
    assert events[-1].data == {"code": "cancelled"}
    assert session_count == 3


@pytest.mark.integration
async def test_chat_cancellation_during_terminal_commit_retries_as_failed(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, investigation_id = await setup_investigation(api_client)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "cancel-during-finalize", "message": "summarize"},
    )
    assert accepted.status_code == 202
    turn_id = accepted.json()["id"]

    first_final_commit_started = asyncio.Event()
    release_first_final_commit = asyncio.Event()
    retry_final_commit_started = asyncio.Event()
    release_retry_final_commit = asyncio.Event()
    session_count = 0

    class GatedSessionContext:
        def __init__(self, gate_commit: int) -> None:
            self._context = session_factory()
            self._gate_commit = gate_commit

        async def __aenter__(self) -> "GatedSessionContext":
            await self._context.__aenter__()
            return self

        async def __aexit__(self, exc_type, exc, traceback) -> bool | None:
            return await self._context.__aexit__(exc_type, exc, traceback)

        async def commit(self) -> None:
            if self._gate_commit == 3:
                first_final_commit_started.set()
                await release_first_final_commit.wait()
            elif self._gate_commit >= 4:
                retry_final_commit_started.set()
                await release_retry_final_commit.wait()
            await self._context.commit()

        def __getattr__(self, name: str) -> object:
            return getattr(self._context, name)

    def controlled_session_local() -> GatedSessionContext:
        nonlocal session_count
        session_count += 1
        # Pause the interrupted commit and every retry until the test releases
        # the durable finalization path.
        return GatedSessionContext(gate_commit=session_count if session_count >= 3 else 0)

    monkeypatch.setattr(chat_service, "SessionLocal", controlled_session_local)
    worker = asyncio.create_task(chat_service.process_chat_one())
    try:
        await asyncio.wait_for(first_final_commit_started.wait(), timeout=3)
    except TimeoutError:
        pytest.fail(f"worker did not reach gated final commit; session count={session_count}")
    async with session_factory() as session:
        before_cancel = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
    assert before_cancel is not None and before_cancel.status == "running"

    worker.cancel()
    await asyncio.wait_for(retry_final_commit_started.wait(), timeout=3)
    worker.cancel()
    assert not worker.done()
    # The retry runs in this worker task. A second cancellation unwinds that
    # SQLAlchemy session, then the worker retries and remains the owner.
    retry_final_commit_started.clear()
    await asyncio.wait_for(retry_final_commit_started.wait(), timeout=3)
    assert not worker.done()
    release_retry_final_commit.set()
    assert await asyncio.wait_for(worker, timeout=3) is True
    async with session_factory() as session:
        cancelled = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        events = list(
            (
                await session.scalars(
                    select(ChatEvent).where(ChatEvent.turn_id == turn_id).order_by(ChatEvent.id)
                )
            ).all()
        )

    assert cancelled is not None
    assert cancelled.status == "failed"
    assert cancelled.failure_code == "cancelled"
    assert cancelled.assistant_text is None
    assert cancelled.evidence_ids == []
    assert [event.kind for event in events] == ["queued", "failed"]
    assert events[-1].data == {"code": "cancelled"}
    assert session_count >= 5


@pytest.mark.integration
async def test_cancelled_chat_retry_cannot_overwrite_a_new_claim(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, investigation_id = await setup_investigation(api_client)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "cancel-reclaim-race", "message": "summarize"},
    )
    assert accepted.status_code == 202
    turn_id = accepted.json()["id"]

    first_commit_started = asyncio.Event()
    release_first_commit = asyncio.Event()
    retry_session_started = asyncio.Event()
    release_retry_session = asyncio.Event()
    newer_responder_started = asyncio.Event()
    release_newer_responder = asyncio.Event()
    session_count = 0
    responder_count = 0

    class BlockingResponder:
        def __init__(self, chunk_delay_seconds: float = 0.2) -> None:
            del chunk_delay_seconds

        async def stream(self, context: str, message: str) -> AsyncIterator[str]:
            del context, message
            nonlocal responder_count
            responder_count += 1
            if responder_count == 1:
                yield "Evidence is insufficient to support a conclusion."
                return
            newer_responder_started.set()
            await release_newer_responder.wait()
            yield "Evidence is insufficient to support a conclusion."

    class GatedSessionContext:
        def __init__(self, ordinal: int) -> None:
            self._context = session_factory()
            self._ordinal = ordinal

        async def __aenter__(self) -> AsyncSession:
            if self._ordinal == 4:
                retry_session_started.set()
                await release_retry_session.wait()
            await self._context.__aenter__()
            return self

        async def __aexit__(self, exc_type, exc, traceback) -> bool | None:
            return await self._context.__aexit__(exc_type, exc, traceback)

        async def commit(self) -> None:
            if self._ordinal == 3:
                first_commit_started.set()
                await release_first_commit.wait()
            await self._context.commit()

        def __getattr__(self, name: str) -> object:
            return getattr(self._context, name)

    def controlled_session_local() -> GatedSessionContext:
        nonlocal session_count
        session_count += 1
        return GatedSessionContext(session_count)

    monkeypatch.setattr(chat_service, "SessionLocal", controlled_session_local)
    monkeypatch.setattr(chat_service, "DeterministicChatResponder", BlockingResponder)
    old_worker = asyncio.create_task(chat_service.process_chat_one())
    try:
        await asyncio.wait_for(first_commit_started.wait(), timeout=3)
    except TimeoutError:
        async with session_factory() as session:
            observed_turn = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        observed = (
            (
                observed_turn.status,
                observed_turn.claim_generation,
            )
            if observed_turn
            else None
        )
        worker_result = (
            old_worker.result() if old_worker.done() and old_worker.exception() is None else None
        )
        pytest.fail(
            f"old worker missed first commit; sessions={session_count}, "
            f"responders={responder_count}, done={old_worker.done()}, "
            f"turn={observed!r}, result={worker_result!r}, "
            f"error={old_worker.exception() if old_worker.done() else None!r}"
        )
    old_worker.cancel()
    await asyncio.wait_for(retry_session_started.wait(), timeout=3)

    async with session_factory() as session:
        turn = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        assert turn is not None and turn.status == "running"
        old_generation = turn.claim_generation
        old_token = turn.claim_token
        turn.started_at = datetime.now(UTC) - timedelta(hours=1)
        await session.commit()

    new_worker = asyncio.create_task(chat_service.process_chat_one())
    await asyncio.wait_for(newer_responder_started.wait(), timeout=3)
    async with session_factory() as session:
        new_claim = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        assert new_claim is not None
        assert new_claim.claim_generation == old_generation + 1
        assert new_claim.claim_token is not None and new_claim.claim_token != old_token
        new_token = new_claim.claim_token

    release_retry_session.set()
    assert await asyncio.wait_for(old_worker, timeout=3) is True
    async with session_factory() as session:
        after_old_finalizer = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        events = list(
            (
                await session.scalars(
                    select(ChatEvent).where(ChatEvent.turn_id == turn_id).order_by(ChatEvent.id)
                )
            ).all()
        )
    assert after_old_finalizer is not None
    assert after_old_finalizer.status == "running"
    assert after_old_finalizer.claim_token == new_token
    assert [event.kind for event in events] == ["queued"]

    release_newer_responder.set()
    assert await asyncio.wait_for(new_worker, timeout=3) is True
    async with session_factory() as session:
        completed = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        terminal_events = list(
            (
                await session.scalars(
                    select(ChatEvent)
                    .where(
                        ChatEvent.turn_id == turn_id,
                        ChatEvent.kind.in_(["completed", "failed"]),
                    )
                    .order_by(ChatEvent.id)
                )
            ).all()
        )
    assert completed is not None and completed.status == "completed"
    assert completed.claim_token == new_token
    assert [event.kind for event in terminal_events] == ["completed"]


@pytest.mark.integration
async def test_cancelled_chat_database_lock_timeout_leaves_lease_reclaimable(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, investigation_id = await setup_investigation(api_client)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "cancel-db-lock-timeout", "message": "summarize"},
    )
    assert accepted.status_code == 202
    turn_id = accepted.json()["id"]
    claim_token = uuid4()
    monkeypatch.setattr(chat_service, "SessionLocal", session_factory)

    async with session_factory() as session:
        turn = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        assert turn is not None
        workspace_id = turn.workspace_id
        turn.status = "running"
        turn.started_at = datetime.now(UTC) - timedelta(hours=1)
        turn.claim_generation = 1
        turn.claim_token = claim_token
        await session.commit()

    lock_holder = session_factory()
    await lock_holder.begin()
    await lock_holder.scalar(select(ChatTurn).where(ChatTurn.id == turn_id).with_for_update())
    current = asyncio.current_task()
    tasks_before = asyncio.all_tasks() - ({current} if current is not None else set())
    started = asyncio.get_running_loop().time()
    persisted = await asyncio.wait_for(
        chat_service._finalize_cancelled_chat_turn(turn_id, workspace_id, claim_token),
        timeout=3,
    )
    elapsed = asyncio.get_running_loop().time() - started
    assert persisted is False
    assert 0.5 <= elapsed < 2.5

    async with session_factory() as session:
        blocked = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
    assert blocked is not None
    assert blocked.status == "running"
    assert blocked.claim_token == claim_token
    await lock_holder.rollback()
    await lock_holder.close()

    tasks_after = asyncio.all_tasks() - ({current} if current is not None else set())
    assert tasks_after <= tasks_before

    class QuickResponder:
        def __init__(self, chunk_delay_seconds: float = 0.2) -> None:
            del chunk_delay_seconds

        async def stream(self, context: str, message: str) -> AsyncIterator[str]:
            del context, message
            yield "Evidence is insufficient to support a conclusion."

    monkeypatch.setattr(chat_service, "DeterministicChatResponder", QuickResponder)
    assert await asyncio.wait_for(chat_service.process_chat_one(), timeout=3) is True
    async with session_factory() as session:
        reclaimed = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
    assert reclaimed is not None
    assert reclaimed.status == "completed"
    assert reclaimed.claim_generation == 2
    assert reclaimed.claim_token != claim_token


@pytest.mark.integration
async def test_chat_cancellation_before_claim_does_not_mutate_queued_turns(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, investigation_id = await setup_investigation(api_client)
    accepted = await asyncio.gather(
        *[
            api_client.post(
                f"/api/v1/investigations/{investigation_id}/chat/turns",
                headers=PRIMARY,
                json={"client_turn_id": f"pre-claim-{index}", "message": "wait"},
            )
            for index in range(2)
        ]
    )
    assert all(response.status_code == 202 for response in accepted)
    turn_ids = {response.json()["id"] for response in accepted}
    session_entry_started = asyncio.Event()
    release_session_entry = asyncio.Event()

    class GatedSessionContext:
        def __init__(self) -> None:
            self._context = session_factory()

        async def __aenter__(self) -> AsyncSession:
            session_entry_started.set()
            await release_session_entry.wait()
            return await self._context.__aenter__()

        async def __aexit__(self, exc_type, exc, traceback) -> bool | None:
            return await self._context.__aexit__(exc_type, exc, traceback)

    monkeypatch.setattr(chat_service, "SessionLocal", GatedSessionContext)
    worker = asyncio.create_task(chat_service.process_chat_one())
    await asyncio.wait_for(session_entry_started.wait(), timeout=3)
    worker.cancel()
    with pytest.raises(asyncio.CancelledError):
        await worker

    async with session_factory() as session:
        turns = list(
            (await session.scalars(select(ChatTurn).where(ChatTurn.id.in_(turn_ids)))).all()
        )
        events = list(
            (await session.scalars(select(ChatEvent).where(ChatEvent.turn_id.in_(turn_ids)))).all()
        )
    assert {str(turn.id) for turn in turns} == turn_ids
    assert all(turn.status == "queued" for turn in turns)
    assert all(turn.claim_token is None and turn.claim_generation == 0 for turn in turns)
    assert {str(event.turn_id) for event in events} == turn_ids
    assert all(event.kind == "queued" for event in events)


@pytest.mark.parametrize("reclaim_before_old_finishes", [False, True])
async def test_reclaimed_chat_claim_fences_stale_worker_finalization(
    reclaim_before_old_finishes: bool,
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_service, "SessionLocal", session_factory)
    _, investigation_id = await setup_investigation(api_client)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": f"fenced-{reclaim_before_old_finishes}", "message": "Summarize."},
    )
    assert accepted.status_code == 202
    turn_id = accepted.json()["id"]
    old_started = asyncio.Event()
    old_release = asyncio.Event()
    new_started = asyncio.Event()
    new_release = asyncio.Event()

    class BarrierResponder:
        def __init__(self, chunk_delay_seconds: float = 0.2) -> None:
            del chunk_delay_seconds

        async def stream(self, context: str, message: str) -> AsyncIterator[str]:
            del context, message
            # Calls are ordered by their entry into the responder: A is old,
            # and the reclaimer B owns the newest durable token.
            if not old_started.is_set():
                old_started.set()
                yield "STALE "
                await old_release.wait()
                yield "Evidence is insufficient to support a conclusion."
                return
            new_started.set()
            if reclaim_before_old_finishes:
                await new_release.wait()
            yield "Evidence is insufficient"
            yield " to support a conclusion."

    monkeypatch.setattr(chat_service, "DeterministicChatResponder", BarrierResponder)
    worker_a = asyncio.create_task(chat_service.process_chat_one())
    await asyncio.wait_for(old_started.wait(), timeout=3)
    async with session_factory() as session:
        turn = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        assert turn is not None
        generation_a = turn.claim_generation
        token_a = turn.claim_token
        turn.started_at = datetime.now(UTC) - timedelta(hours=1)
        await session.commit()

    worker_b = asyncio.create_task(chat_service.process_chat_one())
    await asyncio.wait_for(new_started.wait(), timeout=3)
    if not reclaim_before_old_finishes:
        # The responder barrier establishes the new claim, but the event is
        # signalled before the worker's terminal database commit. Join it
        # before asserting the persisted terminal state.
        assert await asyncio.wait_for(worker_b, timeout=3) is True
    async with session_factory() as session:
        turn = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        assert turn is not None
        assert turn.claim_generation == generation_a + 1
        assert turn.claim_token is not None and turn.claim_token != token_a
        if not reclaim_before_old_finishes:
            assert turn.status == "completed"

    if reclaim_before_old_finishes:
        old_release.set()
        assert await asyncio.wait_for(worker_a, timeout=3) is True
        async with session_factory() as session:
            before_b_finishes = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
            events_before_b = list(
                (
                    await session.scalars(
                        select(ChatEvent).where(ChatEvent.turn_id == turn_id).order_by(ChatEvent.id)
                    )
                ).all()
            )
        assert before_b_finishes is not None and before_b_finishes.status == "running"
        assert [event.kind for event in events_before_b] == ["queued"]
        new_release.set()
        assert await asyncio.wait_for(worker_b, timeout=3) is True
    else:
        old_release.set()
        assert await asyncio.wait_for(worker_a, timeout=3) is True

    async with session_factory() as session:
        final_turn = await session.scalar(select(ChatTurn).where(ChatTurn.id == turn_id))
        events = list(
            (
                await session.scalars(
                    select(ChatEvent).where(ChatEvent.turn_id == turn_id).order_by(ChatEvent.id)
                )
            ).all()
        )
    assert final_turn is not None and final_turn.status == "completed"
    assert final_turn.assistant_text == "Evidence is insufficient to support a conclusion."
    assert [event.kind for event in events] == ["queued", "delta", "delta", "completed"]
    assert [event.data["text"] for event in events[1:3]] == [
        "Evidence is insufficient",
        " to support a conclusion.",
    ]
    assert [event.id for event in events] == sorted(event.id for event in events)
    assert sum(event.kind in {"completed", "failed"} for event in events) == 1
