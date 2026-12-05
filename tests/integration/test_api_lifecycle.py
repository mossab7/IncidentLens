import asyncio

import pytest
from app import main
from app.main import investigation_events
from app.models import (
    AlertReceipt,
    Incident,
    IncidentEvent,
    Investigation,
    InvestigationEvent,
    Workspace,
)
from httpx import AsyncClient
from pytest import MonkeyPatch
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

PRIMARY = {"Authorization": "Bearer dev-owner-token"}
SECONDARY = {"Authorization": "Bearer dev-secondary-token"}
WEBHOOK = {"X-Alertmanager-Token": "change-me-in-production"}


async def test_knowledge_search_rejects_unbounded_query_and_top_k(api_client: AsyncClient) -> None:
    oversized_query = await api_client.get(
        "/api/v1/knowledge/search",
        params={"q": "x" * 1001},
        headers=PRIMARY,
    )
    oversized_top_k = await api_client.get(
        "/api/v1/knowledge/search",
        params={"q": "valid", "top_k": 21},
        headers=PRIMARY,
    )
    zero_top_k = await api_client.get(
        "/api/v1/knowledge/search",
        params={"q": "valid", "top_k": 0},
        headers=PRIMARY,
    )
    assert (
        oversized_query.status_code == oversized_top_k.status_code == zero_top_k.status_code == 422
    )


async def test_workspace_isolation_returns_not_found(api_client: AsyncClient) -> None:
    created = await api_client.post("/api/v1/incidents", headers=PRIMARY, json={"title": "private"})
    assert created.status_code == 201
    incident_id = created.json()["id"]
    read = await api_client.get(f"/api/v1/incidents/{incident_id}", headers=SECONDARY)
    start = await api_client.post(
        f"/api/v1/incidents/{incident_id}/investigations", headers=SECONDARY
    )
    assert read.status_code == start.status_code == 404


async def test_grafana_discovery_is_workspace_scoped_and_bounds_optional_query(
    api_client: AsyncClient, monkeypatch: MonkeyPatch
) -> None:
    calls: list[str] = []

    class FakeGrafana:
        async def search(
            self, workspace_slug: str, query: str, _labels: object
        ) -> list[dict[str, str]]:
            assert workspace_slug == "demo"
            calls.append(query)
            return [
                {
                    "uid": "permitted",
                    "title": "Dashboard",
                    "href": "https://grafana.example/d/permitted",
                }
            ]

    monkeypatch.setattr(main, "configured_grafana", lambda _settings: FakeGrafana())
    created = await api_client.post(
        "/api/v1/incidents", headers=PRIMARY, json={"title": "Grafana test"}
    )
    assert created.status_code == 201
    incident_id = created.json()["id"]
    omitted = await api_client.get(
        f"/api/v1/incidents/{incident_id}/grafana/dashboards", headers=PRIMARY
    )
    maximum = await api_client.get(
        f"/api/v1/incidents/{incident_id}/grafana/dashboards",
        params={"q": "x" * 100},
        headers=PRIMARY,
    )
    oversized = await api_client.get(
        f"/api/v1/incidents/{incident_id}/grafana/dashboards",
        params={"q": "x" * 101},
        headers=PRIMARY,
    )
    cross_workspace = await api_client.get(
        f"/api/v1/incidents/{incident_id}/grafana/dashboards", headers=SECONDARY
    )
    unauthenticated = await api_client.get(f"/api/v1/incidents/{incident_id}/grafana/dashboards")
    assert omitted.status_code == maximum.status_code == 200
    assert omitted.json()["dashboards"][0]["uid"] == "permitted"
    assert calls == ["", "x" * 100]
    assert oversized.status_code == 422
    assert cross_workspace.status_code == 404
    assert unauthenticated.status_code == 401


def alert(status: str, timestamp_key: str, timestamp: str) -> dict[str, object]:
    return {
        "alerts": [
            {
                "fingerprint": "alert-1",
                "status": status,
                timestamp_key: timestamp,
                "labels": {"alertname": "API down"},
            }
        ]
    }


async def test_alertmanager_lifecycle_deduplicates_resolves_and_refires(
    api_client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    firing = alert("firing", "startsAt", "2026-01-01T00:00:00Z")
    first = await api_client.post("/api/v1/webhooks/alertmanager", headers=WEBHOOK, json=firing)
    duplicate = await api_client.post("/api/v1/webhooks/alertmanager", headers=WEBHOOK, json=firing)
    assert first.status_code == duplicate.status_code == 202
    first_delivery = first.json()["alerts"][0]
    duplicate_delivery = duplicate.json()["alerts"][0]
    assert first_delivery["deduplicated"] is False
    assert duplicate_delivery["deduplicated"] is True
    assert first_delivery["incident_id"] == duplicate_delivery["incident_id"]
    async with session_factory() as session:
        count_after_duplicate = await session.scalar(
            select(func.count()).select_from(Incident).where(Incident.fingerprint == "alert-1")
        )
    assert count_after_duplicate == 1
    resolved = alert("resolved", "endsAt", "2026-01-01T01:00:00Z")
    refire = alert("firing", "startsAt", "2026-01-02T00:00:00Z")
    resolved_response = await api_client.post(
        "/api/v1/webhooks/alertmanager", headers=WEBHOOK, json=resolved
    )
    refire_response = await api_client.post(
        "/api/v1/webhooks/alertmanager", headers=WEBHOOK, json=refire
    )
    assert resolved_response.status_code == refire_response.status_code == 202
    async with session_factory() as session:
        count = await session.scalar(
            select(func.count()).select_from(Incident).where(Incident.fingerprint == "alert-1")
        )
        events = await session.scalar(
            select(func.count())
            .select_from(IncidentEvent)
            .where(IncidentEvent.kind == "alert_resolved")
        )
    assert count == 2
    assert events == 1


async def test_concurrent_duplicate_deliveries_create_one_incident(
    api_client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    """Database uniqueness and advisory locking serialize independent deliveries."""
    payload = alert("firing", "startsAt", "2026-02-01T00:00:00Z")
    responses = await asyncio.gather(
        *[
            api_client.post("/api/v1/webhooks/alertmanager", headers=WEBHOOK, json=payload)
            for _ in range(4)
        ]
    )
    assert all(response.status_code == 202 for response in responses)
    async with session_factory() as session:
        count = await session.scalar(
            select(func.count()).select_from(Incident).where(Incident.fingerprint == "alert-1")
        )
    assert count == 1


async def test_webhook_rejects_malformed_alerts(api_client: AsyncClient) -> None:
    valid = await api_client.post(
        "/api/v1/webhooks/alertmanager", headers=WEBHOOK, json={"alerts": [{}]}
    )
    non_object = await api_client.post(
        "/api/v1/webhooks/alertmanager", headers=WEBHOOK, json={"alerts": ["not-an-object"]}
    )
    invalid_labels = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers=WEBHOOK,
        json={"alerts": [{"labels": "not-an-object"}]},
    )
    assert valid.status_code == 202
    assert non_object.status_code == invalid_labels.status_code == 422


async def test_alertmanager_persists_64_character_fingerprint_and_keeps_fallbacks(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    fingerprint = "f" * 64
    response = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers=WEBHOOK,
        json={
            "alerts": [
                {"fingerprint": fingerprint, "labels": {"alertname": "maximum fingerprint"}},
                {"labels": {"alertname": "omitted fingerprint"}},
                {"fingerprint": None, "labels": {"alertname": "null fingerprint"}},
            ]
        },
    )

    assert response.status_code == 202
    async with session_factory() as session:
        incidents = list((await session.scalars(select(Incident))).all())
        receipt_count = await session.scalar(select(func.count()).select_from(AlertReceipt))

    fingerprints = {incident.title: incident.fingerprint for incident in incidents}
    assert len(incidents) == 3
    assert fingerprints["maximum fingerprint"] == fingerprint
    assert fingerprints["omitted fingerprint"] is not None
    assert len(fingerprints["omitted fingerprint"]) == 64
    assert fingerprints["null fingerprint"] is not None
    assert len(fingerprints["null fingerprint"]) == 64
    assert len(set(fingerprints.values())) == 3
    assert receipt_count == 3


@pytest.mark.parametrize("fingerprint", [42, True, [], {}])
async def test_alertmanager_rejects_non_string_fingerprints_without_writes(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    fingerprint: object,
) -> None:
    response = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers=WEBHOOK,
        json={"alerts": [{"fingerprint": fingerprint, "labels": {"alertname": "invalid"}}]},
    )

    assert response.status_code == 422
    async with session_factory() as session:
        incidents = await session.scalar(select(func.count()).select_from(Incident))
        receipts = await session.scalar(select(func.count()).select_from(AlertReceipt))
        events = await session.scalar(select(func.count()).select_from(IncidentEvent))
    assert incidents == receipts == events == 0


async def test_alertmanager_rejects_overlong_fingerprint_batch_atomically(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    response = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers=WEBHOOK,
        json={
            "alerts": [
                {
                    "fingerprint": "valid-prefix-alert",
                    "labels": {"alertname": "must not be stored"},
                },
                {"fingerprint": "x" * 65, "labels": {"alertname": "overlong"}},
            ]
        },
    )

    assert response.status_code == 422
    async with session_factory() as session:
        incidents = await session.scalar(select(func.count()).select_from(Incident))
        receipts = await session.scalar(select(func.count()).select_from(AlertReceipt))
        events = await session.scalar(select(func.count()).select_from(IncidentEvent))
    assert incidents == receipts == events == 0


async def test_alert_webhook_isolated_by_credential_workspace(api_client: AsyncClient) -> None:
    primary = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers=WEBHOOK,
        json=alert("firing", "startsAt", "2026-01-01T00:00:00Z"),
    )
    assert primary.status_code == 202
    # The webhook token determines the workspace; a client payload cannot choose it.
    secondary_token = {"X-Alertmanager-Token": "secondary-webhook"}
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        # This token is deliberately not configured, even with a supplied workspace field.
        rejected = await api_client.post(
            "/api/v1/webhooks/alertmanager",
            headers=secondary_token,
            json={**alert("firing", "startsAt", "2026-01-01T00:00:00Z"), "workspace": "demo"},
        )
        assert rejected.status_code == 401
    finally:
        get_settings.cache_clear()


async def test_sse_last_event_id_replays_in_order_and_rejects_invalid_cursor(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setattr(main, "SessionLocal", session_factory)
    created = await api_client.post("/api/v1/incidents", headers=PRIMARY, json={"title": "stream"})
    investigation_response = await api_client.post(
        f"/api/v1/incidents/{created.json()['id']}/investigations", headers=PRIMARY
    )
    investigation_id = investigation_response.json()["id"]
    async with session_factory() as session:
        investigation = await session.get(Investigation, investigation_id)
        assert investigation is not None
        session.add_all(
            [
                InvestigationEvent(
                    investigation_id=investigation.id, kind="evidence", data={"n": 1}
                ),
                InvestigationEvent(
                    investigation_id=investigation.id, kind="completed", data={"n": 2}
                ),
            ]
        )
        await session.commit()
        events = list(
            (
                await session.scalars(
                    select(InvestigationEvent)
                    .where(InvestigationEvent.investigation_id == investigation.id)
                    .order_by(InvestigationEvent.id)
                )
            ).all()
        )
        workspace = await session.get(Workspace, investigation.workspace_id)
        assert workspace is not None
        response = await investigation_events(
            investigation_id=investigation.id,
            after=0,
            last_event_id=str(events[0].id),
            workspace=workspace,
            session=session,
        )
        first = await anext(response.body_iterator)
    assert f"id: {events[1].id}" in first
    invalid = await api_client.get(
        f"/api/v1/investigations/{investigation_id}/events",
        headers={**PRIMARY, "Last-Event-ID": "bad"},
    )
    assert invalid.status_code == 400
