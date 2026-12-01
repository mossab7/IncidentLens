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
                content={"observation": private_marker},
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

    monkeypatch.setattr(chat_service, "DeterministicChatResponder", SlowResponder)
    accepted = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "cancel-turn", "message": "cancel"},
    )
    task = asyncio.create_task(chat_service.process_chat_one())
    for _ in range(40):
        await asyncio.sleep(0.01)
        async with session_factory() as session:
            current = await session.scalar(
                select(ChatTurn).where(ChatTurn.id == accepted.json()["id"])
            )
            if current is not None and current.status == "running":
                break
    task.cancel()
    assert await asyncio.wait_for(task, timeout=2) is True
    async with session_factory() as session:
        cancelled = await session.scalar(
            select(ChatTurn).where(ChatTurn.id == accepted.json()["id"])
        )
    assert cancelled is not None and cancelled.failure_code == "cancelled"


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
        assert await asyncio.wait_for(worker_b, timeout=3) is True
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
