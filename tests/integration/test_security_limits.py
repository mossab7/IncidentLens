import asyncio
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from app.models import (
    AlertReceipt,
    Incident,
    IncidentEvent,
    Investigation,
    Workspace,
    WorkspaceRateLimit,
)
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

PRIMARY = {"Authorization": "Bearer dev-owner-token"}
ALERTMANAGER = {"X-Alertmanager-Token": "change-me-in-production"}


async def _incident(api_client: AsyncClient) -> str:
    response = await api_client.post(
        "/api/v1/incidents", headers=PRIMARY, json={"title": "security limits"}
    )
    assert response.status_code == 201
    return response.json()["id"]


@pytest.mark.integration
async def test_body_cap_returns_413_before_json_parsing(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers={**ALERTMANAGER, "Content-Type": "application/json"},
        content=b"{" + b" " * 1_048_576,
    )

    assert response.status_code == 413
    assert "request body exceeds" in response.json()["detail"]


@pytest.mark.integration
async def test_alertmanager_limits_reject_whole_payload_without_partial_writes(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    aggregate_oversized_labels = {f"k{index:02d}" + "k" * 125: "v" * 512 for index in range(32)}
    assert len(aggregate_oversized_labels) <= 64
    assert all(len(key.encode("utf-8")) <= 128 for key in aggregate_oversized_labels)
    assert all(len(value.encode("utf-8")) <= 512 for value in aggregate_oversized_labels.values())
    assert (
        sum(
            len(key.encode("utf-8")) + len(value.encode("utf-8"))
            for key, value in aggregate_oversized_labels.items()
        )
        > 16_384
    )
    payloads = [
        {"alerts": [{"labels": {"alertname": "would-write"}}, {"labels": {}}] * 51},
        {"alerts": [{"labels": {f"label-{index}": "v" for index in range(65)}}]},
        {"alerts": [{"labels": {"é" * 65: "v"}}]},
        {"alerts": [{"labels": {"name": "é" * 257}}]},
        {"alerts": [{"labels": aggregate_oversized_labels}]},
    ]
    for payload in payloads:
        response = await api_client.post(
            "/api/v1/webhooks/alertmanager", headers=ALERTMANAGER, json=payload
        )
        assert response.status_code == 422

    async with session_factory() as session:
        assert await session.scalar(select(func.count(Incident.id))) == 0
        assert await session.scalar(select(func.count(AlertReceipt.id))) == 0


@pytest.mark.integration
async def test_authenticated_invalid_alert_attempts_consume_quota_but_invalid_auth_does_not(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    labels = {f"k{index:02d}" + "k" * 125: "v" * 512 for index in range(32)}
    payload = {"alerts": [{"labels": labels}]}

    unauthorized = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers={"X-Alertmanager-Token": "invalid-token"},
        json=payload,
    )
    assert unauthorized.status_code == 401
    async with session_factory() as session:
        assert await session.scalar(select(func.count(WorkspaceRateLimit.workspace_id))) == 0

    for _ in range(60):
        response = await api_client.post(
            "/api/v1/webhooks/alertmanager", headers=ALERTMANAGER, json=payload
        )
        assert response.status_code == 422
    exhausted = await api_client.post(
        "/api/v1/webhooks/alertmanager", headers=ALERTMANAGER, json=payload
    )
    assert exhausted.status_code == 429
    assert 1 <= int(exhausted.headers["Retry-After"]) <= 60

    async with session_factory() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        assert workspace is not None
        counter = await session.get(WorkspaceRateLimit, (workspace.id, "alertmanager"))
        assert counter is not None and counter.request_count == 61
        assert await session.scalar(select(func.count(Incident.id))) == 0
        assert await session.scalar(select(func.count(AlertReceipt.id))) == 0


@pytest.mark.integration
async def test_mixed_overlong_fingerprint_batch_consumes_quota_without_alert_writes(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    response = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers=ALERTMANAGER,
        json={
            "alerts": [
                {
                    "fingerprint": "valid-prefix",
                    "labels": {"alertname": "must not be stored"},
                },
                {
                    "fingerprint": "f" * 65,
                    "labels": {"alertname": "rejected fingerprint"},
                },
            ]
        },
    )

    assert response.status_code == 422
    async with session_factory() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        assert workspace is not None
        counter = await session.get(WorkspaceRateLimit, (workspace.id, "alertmanager"))
        assert counter is not None
        assert counter.request_count == 1
        assert await session.scalar(select(func.count(Incident.id))) == 0
        assert await session.scalar(select(func.count(AlertReceipt.id))) == 0
        assert await session.scalar(select(func.count(IncidentEvent.id))) == 0


@pytest.mark.integration
async def test_alertmanager_accepts_utf8_label_byte_boundaries(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers=ALERTMANAGER,
        json={"alerts": [{"fingerprint": "utf8-boundary", "labels": {"é" * 64: "界" * 170}}]},
    )

    assert response.status_code == 202


@pytest.mark.integration
async def test_chunked_oversize_body_is_rejected_before_json_parsing(
    api_client: AsyncClient,
) -> None:
    async def chunks():
        yield b"{" + b"x" * 600_000
        yield b"y" * 500_000

    response = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers={**ALERTMANAGER, "Content-Type": "application/json"},
        content=chunks(),
    )

    assert response.status_code == 413


@pytest.mark.integration
async def test_concurrent_investigation_admission_caps_workspace_at_eight(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    incident_id = await _incident(api_client)
    async with session_factory() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        assert workspace is not None
        session.add_all(
            Investigation(
                workspace_id=workspace.id,
                incident_id=UUID(incident_id),
                status="queued",
            )
            for _ in range(7)
        )
        await session.commit()

    async def start() -> int:
        response = await api_client.post(
            f"/api/v1/incidents/{incident_id}/investigations", headers=PRIMARY
        )
        return response.status_code

    statuses = await asyncio.gather(*(start() for _ in range(5)))
    assert statuses.count(202) == 1
    assert statuses.count(429) == 4
    async with session_factory() as session:
        count = await session.scalar(
            select(func.count(Investigation.id)).where(
                Investigation.workspace_id == workspace.id,
                Investigation.status.in_(("queued", "running")),
            )
        )
    assert count == 8


@pytest.mark.integration
async def test_general_fixed_window_is_shared_atomic_and_saturates_at_quota(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Start just after a database-minute boundary. The limiter deliberately uses
    # PostgreSQL's clock, so a burst that straddles a boundary may correctly admit
    # requests in both windows and cannot prove single-window saturation.
    async with session_factory() as session:
        database_now = await session.scalar(select(func.clock_timestamp()))
    assert database_now is not None
    fractional_second = database_now.second + database_now.microsecond / 1_000_000
    anchor_wait_started = time.monotonic()
    await asyncio.sleep(62 - fractional_second)
    anchor_wait_elapsed = time.monotonic() - anchor_wait_started
    async with session_factory() as session:
        batch_window = await session.scalar(
            select(func.date_trunc("minute", func.clock_timestamp()))
        )
    assert batch_window is not None

    async def request() -> int:
        response = await api_client.get("/api/v1/incidents", headers=PRIMARY)
        if response.status_code == 429:
            assert 1 <= int(response.headers["Retry-After"]) <= 60
        return response.status_code

    burst_started = time.monotonic()
    statuses = await asyncio.gather(*(request() for _ in range(125)))
    burst_elapsed = time.monotonic() - burst_started
    async with session_factory() as session:
        observed_window = await session.scalar(
            select(func.date_trunc("minute", func.clock_timestamp()))
        )
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        assert workspace is not None
        counter = await session.get(WorkspaceRateLimit, (workspace.id, "general"))
        assert counter is not None
        print(
            "fixed_window_quota_diagnostic "
            f"window={batch_window.isoformat()} "
            f"observed_window={observed_window.isoformat() if observed_window else None} "
            f"anchor_wait={anchor_wait_elapsed:.3f}s burst_elapsed={burst_elapsed:.3f}s "
            f"http_200={statuses.count(200)} http_429={statuses.count(429)} "
            f"counter={counter.request_count} "
            f"counter_window={counter.window_started_at.isoformat()}"
        )
        assert observed_window == batch_window, "quota burst crossed its anchored DB minute"
        assert counter.window_started_at == batch_window
        assert counter.request_count == 121
    assert statuses.count(200) == 120
    assert statuses.count(429) == 5


@pytest.mark.integration
async def test_expensive_operations_consume_general_and_expensive_quotas_atomically(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    statuses = []
    for _ in range(21):
        response = await api_client.get(
            "/api/v1/knowledge/search", headers=PRIMARY, params={"q": "limit test"}
        )
        statuses.append(response.status_code)
    assert statuses[:20] == [503] * 20
    assert statuses[20] == 429

    async with session_factory() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        assert workspace is not None
        counters = {
            row.route_class: row.request_count
            for row in (
                await session.scalars(
                    select(WorkspaceRateLimit).where(
                        WorkspaceRateLimit.workspace_id == workspace.id
                    )
                )
            ).all()
        }
    assert counters == {"general": 21, "expensive": 21}


@pytest.mark.integration
async def test_alertmanager_has_separate_shared_quota_and_storage_stays_bounded(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    statuses = []
    for _ in range(61):
        response = await api_client.post(
            "/api/v1/webhooks/alertmanager", headers=ALERTMANAGER, json={"alerts": []}
        )
        statuses.append(response.status_code)
        if response.status_code == 429:
            assert 1 <= int(response.headers["Retry-After"]) <= 60
    assert statuses[:60] == [202] * 60
    assert statuses[60] == 429

    async with session_factory() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        assert workspace is not None
        row_count = await session.scalar(
            select(func.count())
            .select_from(WorkspaceRateLimit)
            .where(WorkspaceRateLimit.workspace_id == workspace.id)
        )
        counter = await session.get(WorkspaceRateLimit, (workspace.id, "alertmanager"))
        assert counter is not None
        assert counter.request_count == 61
    assert row_count == 1


@pytest.mark.integration
async def test_fixed_window_counter_resets_and_never_creates_extra_route_rows(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await api_client.get("/api/v1/incidents", headers=PRIMARY)
    async with session_factory() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        assert workspace is not None
        counter = await session.get(WorkspaceRateLimit, (workspace.id, "general"))
        assert counter is not None
        counter.window_started_at = datetime.now(UTC) - timedelta(minutes=2)
        counter.request_count = 120
        await session.commit()

    response = await api_client.get("/api/v1/incidents", headers=PRIMARY)
    assert response.status_code == 200
    async with session_factory() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        assert workspace is not None
        rows = (
            await session.scalars(
                select(WorkspaceRateLimit).where(WorkspaceRateLimit.workspace_id == workspace.id)
            )
        ).all()
        counter = await session.get(WorkspaceRateLimit, (workspace.id, "general"))
    assert len(rows) == 1
    assert counter is not None and counter.request_count == 1
