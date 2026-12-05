from __future__ import annotations

import asyncio
import json
import secrets

import pytest
from app import auth, main
from app.config import Settings
from app.models import Workspace, WorkspaceRateLimit
from httpx import AsyncClient
from prometheus_client.parser import text_string_to_metric_families
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

OWNER = secrets.token_hex(32)
VIEWER = secrets.token_hex(32)
RESPONDER = secrets.token_hex(32)
FOREIGN_RESPONDER = secrets.token_hex(32)
WEBHOOK = secrets.token_hex(32)


class DeterministicEmbeddingFixture:
    model = "role-test-embedding"
    version = "1"
    dimensions = 768

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.01] * self.dimensions for _ in texts]


@pytest.fixture(autouse=True)
def role_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        security_mode="production",
        dev_workspace_tokens="",
        dev_workspace_role_tokens="",
        workspace_tokens=SecretStr(f"{OWNER}:demo"),
        workspace_role_tokens=SecretStr(
            f"{VIEWER}:demo:viewer,{RESPONDER}:demo:responder,"
            f"{FOREIGN_RESPONDER}:secondary:responder"
        ),
        webhook_workspace_tokens=SecretStr(f"{WEBHOOK}:demo"),
        grafana_url="http://grafana.test:3000",
        grafana_public_url="https://grafana.example.test/observe",
        grafana_allowed_cidrs="127.0.0.0/8",
        grafana_api_key=SecretStr("fixture-token-never-committed"),
        grafana_workspace_dashboards=json.dumps(
            {"demo": ["incidentlens_api"], "secondary": ["payments_42"]}
        ),
        grafana_variable_labels="service",
    )
    settings.validate_security_configuration()
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    monkeypatch.setattr(
        main, "configured_embedding", lambda _settings: DeterministicEmbeddingFixture()
    )


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.anyio
async def test_effective_session_role_is_bound_to_token_and_workspace(
    api_client: AsyncClient,
) -> None:
    assert (await api_client.get("/api/v1/session")).status_code == 401
    assert (
        await api_client.get("/api/v1/session", headers={"Authorization": "Bearer invalid"})
    ).status_code == 401
    for token, expected in (
        (OWNER, {"workspace": "demo", "role": "owner"}),
        (VIEWER, {"workspace": "demo", "role": "viewer"}),
        (RESPONDER, {"workspace": "demo", "role": "responder"}),
        (FOREIGN_RESPONDER, {"workspace": "secondary", "role": "responder"}),
    ):
        response = await api_client.get(
            "/api/v1/session",
            headers={
                **auth_header(token),
                "X-Workspace-Slug": "forged",
                "X-Workspace-Role": "owner",
            },
        )
        assert response.status_code == 200
        assert response.json() == expected


@pytest.mark.anyio
async def test_role_matrix_enforces_every_mutating_workspace_api(api_client: AsyncClient) -> None:
    viewer = auth_header(VIEWER)
    responder = auth_header(RESPONDER)
    owner = auth_header(OWNER)

    assert (await api_client.get("/api/v1/incidents", headers=viewer)).status_code == 200
    assert (
        await api_client.post(
            "/api/v1/incidents",
            headers=viewer,
            json={"title": "forbidden", "workspace_id": "secondary", "role": "owner"},
        )
    ).status_code == 403

    created_by_responder = await api_client.post(
        "/api/v1/incidents", headers=responder, json={"title": "Responder incident"}
    )
    created_by_owner = await api_client.post(
        "/api/v1/incidents", headers=owner, json={"title": "Owner incident"}
    )
    assert created_by_responder.status_code == created_by_owner.status_code == 201
    incident_id = created_by_responder.json()["id"]

    for token in (VIEWER, RESPONDER):
        denied = await api_client.post(
            "/api/v1/knowledge/sources",
            headers={**auth_header(token), "X-Workspace-Role": "owner"},
            json={"title": "Runbook", "content": "Workspace operation"},
        )
        assert denied.status_code == 403
    ingested = await api_client.post(
        "/api/v1/knowledge/sources",
        headers=owner,
        json={"title": "Runbook", "content": "Workspace operation"},
    )
    assert ingested.status_code == 201

    assert (
        await api_client.post(f"/api/v1/incidents/{incident_id}/resolve", headers=viewer)
    ).status_code == 403
    assert (
        await api_client.post(f"/api/v1/incidents/{incident_id}/resolve", headers=responder)
    ).status_code == 200
    assert (
        await api_client.post(
            f"/api/v1/incidents/{created_by_owner.json()['id']}/resolve", headers=owner
        )
    ).status_code == 200
    assert (
        await api_client.post(f"/api/v1/incidents/{incident_id}/investigations", headers=viewer)
    ).status_code == 403

    started = await api_client.post(
        f"/api/v1/incidents/{incident_id}/investigations", headers=responder
    )
    owner_started = await api_client.post(
        f"/api/v1/incidents/{created_by_owner.json()['id']}/investigations", headers=owner
    )
    assert started.status_code == owner_started.status_code == 202
    investigation_id = started.json()["id"]

    chat_path = f"/api/v1/investigations/{investigation_id}/chat/turns"
    assert (
        await api_client.post(
            chat_path,
            headers=viewer,
            json={"client_turn_id": "viewer-denied", "message": "No write"},
        )
    ).status_code == 403
    assert (
        await api_client.post(
            chat_path,
            headers=responder,
            json={"client_turn_id": "responder-turn", "message": "Analyze evidence"},
        )
    ).status_code == 202
    assert (
        await api_client.post(
            chat_path,
            headers=owner,
            json={"client_turn_id": "owner-turn", "message": "Analyze evidence"},
        )
    ).status_code == 202

    foreign_read = await api_client.get(
        f"/api/v1/incidents/{incident_id}", headers=auth_header(FOREIGN_RESPONDER)
    )
    foreign_write = await api_client.post(
        f"/api/v1/incidents/{incident_id}/resolve", headers=auth_header(FOREIGN_RESPONDER)
    )
    assert foreign_read.status_code == foreign_write.status_code == 404


@pytest.mark.anyio
async def test_parallel_viewer_mutations_are_denied_without_partial_writes(
    api_client: AsyncClient,
) -> None:
    results = await asyncio.gather(
        *[
            api_client.post(
                "/api/v1/incidents",
                headers=auth_header(VIEWER),
                json={"title": f"forbidden-{index}", "role": "owner"},
            )
            for index in range(24)
        ]
    )
    assert all(response.status_code == 403 for response in results)
    incidents = await api_client.get("/api/v1/incidents", headers=auth_header(OWNER))
    assert incidents.status_code == 200
    assert incidents.json() == []


@pytest.mark.anyio
async def test_denied_viewer_request_consumes_general_workspace_quota(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    denied = await api_client.post(
        "/api/v1/knowledge/sources",
        headers=auth_header(VIEWER),
        json={"title": "Viewer write", "content": "This must remain forbidden."},
    )
    assert denied.status_code == 403

    async with session_factory() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        assert workspace is not None
        general = await session.get(WorkspaceRateLimit, (workspace.id, "general"))
        expensive = await session.get(WorkspaceRateLimit, (workspace.id, "expensive"))
        assert general is not None and general.request_count == 1
        assert expensive is None


@pytest.mark.anyio
async def test_role_and_alertmanager_credentials_cannot_cross_authentication_boundaries(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    role_as_webhook = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers={"X-Alertmanager-Token": VIEWER},
        json={"alerts": []},
    )
    webhook_as_user = await api_client.get("/api/v1/session", headers=auth_header(WEBHOOK))
    assert role_as_webhook.status_code == 401
    assert webhook_as_user.status_code == 401

    async with session_factory() as session:
        assert await session.scalar(select(Workspace)) is None
        assert (await session.scalars(select(WorkspaceRateLimit))).all() == []


@pytest.mark.anyio
async def test_monitoring_dashboard_uses_only_workspace_allowlisted_uid(
    api_client: AsyncClient,
) -> None:
    allowed = await api_client.get("/api/v1/monitoring/dashboard", headers=auth_header(VIEWER))
    denied = await api_client.get(
        "/api/v1/monitoring/dashboard", headers=auth_header(FOREIGN_RESPONDER)
    )
    assert allowed.status_code == 200
    assert allowed.json() == {
        "dashboard": {
            "uid": "incidentlens_api",
            "title": "IncidentLens API",
            "href": "https://grafana.example.test/observe/d/incidentlens_api",
        }
    }
    assert denied.status_code == 404


@pytest.mark.anyio
async def test_metrics_use_normalized_route_and_count_known_http_request(
    api_client: AsyncClient,
) -> None:
    missing_id = "00000000-0000-0000-0000-000000000001"
    response = await api_client.get(f"/api/v1/incidents/{missing_id}", headers=auth_header(OWNER))
    assert response.status_code == 404
    metrics = await api_client.get("/metrics")
    assert metrics.status_code == 200
    samples = [
        sample
        for family in text_string_to_metric_families(metrics.text)
        for sample in family.samples
        if sample.name == "incidentlens_api_requests_total"
    ]
    assert any(
        sample.labels
        == {
            "method": "GET",
            "route": "/api/v1/incidents/{incident_id}",
            "status": "404",
        }
        for sample in samples
    )
    assert missing_id not in metrics.text
