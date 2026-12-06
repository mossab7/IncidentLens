from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from app.models import Investigation, Workspace
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

PRIMARY = {"Authorization": "Bearer dev-owner-token"}
SECONDARY = {"Authorization": "Bearer dev-secondary-token"}


async def create_incident(api_client: AsyncClient, headers: dict[str, str]) -> str:
    response = await api_client.post(
        "/api/v1/incidents", headers=headers, json={"title": "history test incident"}
    )
    assert response.status_code == 201
    return response.json()["id"]


@pytest.mark.integration
async def test_investigation_history_is_empty_without_a_next_cursor(
    api_client: AsyncClient,
) -> None:
    incident_id = await create_incident(api_client, PRIMARY)

    response = await api_client.get(
        f"/api/v1/incidents/{incident_id}/investigations", headers=PRIMARY
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "next_before_created_at": None,
        "next_before_id": None,
    }


@pytest.mark.integration
async def test_investigation_history_keyset_pages_are_stable_with_tied_timestamps(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    incident_id = await create_incident(api_client, PRIMARY)
    shared_time = datetime(2025, 1, 1, tzinfo=UTC)
    later_time = shared_time + timedelta(seconds=1)
    ids = [UUID(int=value) for value in (101, 102, 103, 104, 105)]
    timestamps = [shared_time, later_time, shared_time, later_time, shared_time]

    async with session_factory() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        assert workspace is not None
        session.add_all(
            Investigation(
                id=investigation_id,
                workspace_id=workspace.id,
                incident_id=UUID(incident_id),
                status="completed",
                tool_calls=index,
                finding={"headline": f"finding-{index}"},
                created_at=created_at,
                completed_at=created_at,
            )
            for index, (investigation_id, created_at) in enumerate(
                zip(ids, timestamps, strict=True), start=1
            )
        )
        await session.commit()

    expected_ids = [
        str(value)
        for value, _ in sorted(
            zip(ids, timestamps, strict=True),
            key=lambda item: (item[1], item[0]),
            reverse=True,
        )
    ]
    collected: list[dict[str, object]] = []
    cursor: dict[str, str] = {}
    while True:
        response = await api_client.get(
            f"/api/v1/incidents/{incident_id}/investigations",
            headers=PRIMARY,
            params={"limit": 2, **cursor},
        )
        assert response.status_code == 200
        page = response.json()
        collected.extend(page["items"])
        assert len(page["items"]) <= 2
        if page["next_before_id"] is None:
            assert page["next_before_created_at"] is None
            break
        assert page["next_before_created_at"] is not None
        cursor = {
            "before_created_at": page["next_before_created_at"],
            "before_id": page["next_before_id"],
        }

    assert [item["id"] for item in collected] == expected_ids
    assert len({item["id"] for item in collected}) == len(ids)
    assert all(
        set(item)
        == {
            "id",
            "incident_id",
            "status",
            "tool_calls",
            "finding",
            "created_at",
            "completed_at",
        }
        for item in collected
    )
    assert [item["tool_calls"] for item in collected] == [4, 2, 5, 3, 1]
    assert [item["finding"]["headline"] for item in collected] == [
        "finding-4",
        "finding-2",
        "finding-5",
        "finding-3",
        "finding-1",
    ]


@pytest.mark.integration
async def test_investigation_history_rejects_invalid_limits_and_partial_cursors(
    api_client: AsyncClient,
) -> None:
    incident_id = await create_incident(api_client, PRIMARY)
    base = f"/api/v1/incidents/{incident_id}/investigations"

    for limit in (0, 101):
        response = await api_client.get(base, headers=PRIMARY, params={"limit": limit})
        assert response.status_code == 422

    partial_timestamp = await api_client.get(
        base,
        headers=PRIMARY,
        params={"before_created_at": "2025-01-01T00:00:00Z"},
    )
    partial_id = await api_client.get(
        base,
        headers=PRIMARY,
        params={"before_id": str(uuid4())},
    )
    malformed_timestamp = await api_client.get(
        base,
        headers=PRIMARY,
        params={"before_created_at": "not-a-timestamp", "before_id": str(uuid4())},
    )
    malformed_id = await api_client.get(
        base,
        headers=PRIMARY,
        params={"before_created_at": "2025-01-01T00:00:00Z", "before_id": "not-a-uuid"},
    )
    assert (
        partial_timestamp.status_code
        == partial_id.status_code
        == malformed_timestamp.status_code
        == malformed_id.status_code
        == 422
    )


@pytest.mark.integration
async def test_investigation_history_requires_auth_and_hides_foreign_incidents(
    api_client: AsyncClient,
) -> None:
    owned_incident_id = await create_incident(api_client, PRIMARY)
    foreign_incident_id = await create_incident(api_client, SECONDARY)
    missing_incident_id = str(uuid4())

    unauthorized = await api_client.get(f"/api/v1/incidents/{owned_incident_id}/investigations")
    assert unauthorized.status_code == 401

    foreign = await api_client.get(
        f"/api/v1/incidents/{foreign_incident_id}/investigations", headers=PRIMARY
    )
    missing = await api_client.get(
        f"/api/v1/incidents/{missing_incident_id}/investigations", headers=PRIMARY
    )
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()
