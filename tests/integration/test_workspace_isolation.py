import hashlib
import secrets
from uuid import uuid4

import pytest
from app import main
from app.config import Settings
from app.models import (
    AlertReceipt,
    Evidence,
    Incident,
    IncidentEvent,
    Investigation,
    Workspace,
)
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

PRIMARY = {"Authorization": "Bearer dev-owner-token"}
SECONDARY = {"Authorization": "Bearer dev-secondary-token"}


class DeterministicEmbeddings:
    model = "workspace-isolation-test"
    version = "v1"
    dimensions = 768

    async def embed(self, texts: list[str]) -> list[list[float]]:
        output: list[list[float]] = []
        for value in texts:
            vector = [0.0] * self.dimensions
            index = int.from_bytes(hashlib.sha256(value.encode()).digest()[:4], "big") % 768
            vector[index] = 1.0
            output.append(vector)
        return output


@pytest.mark.integration
async def test_foreign_workspace_ids_are_hidden_across_http_resources(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = await api_client.post(
        "/api/v1/incidents", headers=PRIMARY, json={"title": "tenant alpha secret"}
    )
    second = await api_client.post(
        "/api/v1/incidents", headers=SECONDARY, json={"title": "tenant beta secret"}
    )
    assert first.status_code == second.status_code == 201
    incident_id = first.json()["id"]
    foreign_incident = second.json()["id"]

    investigation = await api_client.post(
        f"/api/v1/incidents/{incident_id}/investigations", headers=PRIMARY
    )
    foreign_investigation = await api_client.post(
        f"/api/v1/incidents/{foreign_incident}/investigations", headers=SECONDARY
    )
    assert investigation.status_code == foreign_investigation.status_code == 202
    investigation_id = investigation.json()["id"]

    hidden_routes = [
        ("GET", f"/api/v1/incidents/{incident_id}", None),
        ("POST", f"/api/v1/incidents/{incident_id}/resolve", None),
        ("POST", f"/api/v1/incidents/{incident_id}/investigations", None),
        ("GET", f"/api/v1/incidents/{incident_id}/grafana/dashboards", None),
        ("GET", f"/api/v1/investigations/{investigation_id}", None),
        ("GET", f"/api/v1/investigations/{investigation_id}/events", None),
        (
            "POST",
            f"/api/v1/investigations/{investigation_id}/chat/turns",
            {"client_turn_id": "foreign-attempt", "message": "do not expose"},
        ),
    ]
    for method, path, json_body in hidden_routes:
        response = await api_client.request(method, path, headers=SECONDARY, json=json_body)
        assert response.status_code == 404, (method, path, response.text)
        assert "tenant alpha secret" not in response.text

    turn = await api_client.post(
        f"/api/v1/investigations/{investigation_id}/chat/turns",
        headers=PRIMARY,
        json={"client_turn_id": "private-turn", "message": "private question"},
    )
    assert turn.status_code == 202
    turn_id = turn.json()["id"]
    hidden_turn = await api_client.get(
        f"/api/v1/investigations/{investigation_id}/chat/turns/{turn_id}/events",
        headers=SECONDARY,
    )
    assert hidden_turn.status_code == 404
    assert "private question" not in hidden_turn.text

    async with session_factory() as session:
        owner_ws = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        owner_investigation = await session.scalar(
            select(Investigation).where(Investigation.id == investigation_id)
        )
        assert owner_ws is not None and owner_investigation is not None
        evidence = Evidence(
            investigation_id=owner_investigation.id,
            workspace_id=owner_ws.id,
            tool="test",
            provenance="private evidence provenance",
            content={"secret": "alpha evidence"},
        )
        session.add(evidence)
        await session.commit()
        evidence_id = str(evidence.id)
    hidden_evidence = await api_client.get(
        f"/api/v1/investigations/{investigation_id}/chat/evidence/{evidence_id}",
        headers=SECONDARY,
    )
    assert hidden_evidence.status_code == 404
    assert "alpha evidence" not in hidden_evidence.text

    monkeypatch.setattr(main, "configured_embedding", lambda _settings: DeterministicEmbeddings())
    ingested = await api_client.post(
        "/api/v1/knowledge/sources",
        headers=PRIMARY,
        json={
            "title": "alpha private runbook",
            "content": "# alpha-marker\n\nredacted-alpha-observation",
        },
    )
    assert ingested.status_code == 201
    owner_search = await api_client.get(
        "/api/v1/knowledge/search", headers=PRIMARY, params={"q": "redacted-alpha-observation"}
    )
    other_search = await api_client.get(
        "/api/v1/knowledge/search", headers=SECONDARY, params={"q": "redacted-alpha-observation"}
    )
    assert owner_search.status_code == other_search.status_code == 200
    assert owner_search.json()
    assert all("redacted-alpha-observation" not in row["content"] for row in other_search.json())
    assert all(row["title"] != "alpha private runbook" for row in other_search.json())


@pytest.mark.integration
async def test_composite_incident_workspace_constraints_reject_foreign_links(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        alpha = Workspace(slug=f"db-alpha-{uuid4().hex}")
        beta = Workspace(slug=f"db-beta-{uuid4().hex}")
        session.add_all([alpha, beta])
        await session.flush()
        incident = Incident(workspace_id=alpha.id, title="alpha", labels={})
        session.add(incident)
        await session.commit()
        incident_id = incident.id
        alpha_id, beta_id = alpha.id, beta.id

    async with session_factory() as session:
        invalid = Investigation(
            workspace_id=beta_id, incident_id=incident_id, status="queued", tool_calls=0
        )
        session.add(invalid)
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with session_factory() as session:
        invalid_receipt = AlertReceipt(
            workspace_id=beta_id,
            incident_id=incident_id,
            payload_hash="hash",
            source_key="key",
        )
        session.add(invalid_receipt)
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with session_factory() as session:
        invalid_event = IncidentEvent(
            workspace_id=beta_id, incident_id=incident_id, kind="forged", data={}
        )
        session.add(invalid_event)
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    # The legitimate tenant relationship remains insertable for all three records.
    async with session_factory() as session:
        investigation = Investigation(
            workspace_id=alpha_id, incident_id=incident_id, status="queued", tool_calls=0
        )
        session.add_all(
            [
                investigation,
                AlertReceipt(
                    workspace_id=alpha_id,
                    incident_id=incident_id,
                    payload_hash="valid-hash",
                    source_key="valid-key",
                ),
                IncidentEvent(
                    workspace_id=alpha_id, incident_id=incident_id, kind="valid", data={}
                ),
            ]
        )
        await session.commit()


@pytest.mark.integration
async def test_user_workspace_is_selected_only_by_authenticated_token(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    attempted_selection = {
        **PRIMARY,
        "X-Workspace-Slug": "secondary",
        "X-Workspace-ID": str(uuid4()),
    }
    created = await api_client.post(
        "/api/v1/incidents",
        headers=attempted_selection,
        json={"title": "token-owned incident", "workspace_id": "secondary"},
    )
    assert created.status_code == 201
    incident_id = created.json()["id"]

    owner_detail = await api_client.get(f"/api/v1/incidents/{incident_id}", headers=PRIMARY)
    foreign_detail = await api_client.get(f"/api/v1/incidents/{incident_id}", headers=SECONDARY)
    foreign_list = await api_client.get("/api/v1/incidents", headers=SECONDARY)
    assert owner_detail.status_code == 200
    assert foreign_detail.status_code == 404
    assert foreign_detail.json() == {"detail": "incident not found"}
    assert all(row["id"] != incident_id for row in foreign_list.json())

    async with session_factory() as session:
        incident = await session.get(Incident, incident_id)
        owner_workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo"))
        foreign_workspace = await session.scalar(
            select(Workspace).where(Workspace.slug == "secondary")
        )
        assert incident is not None and owner_workspace is not None
        assert foreign_workspace is not None
        assert incident.workspace_id == owner_workspace.id
        assert incident.workspace_id != foreign_workspace.id


@pytest.mark.integration
async def test_webhook_token_controls_tenant_despite_payload_and_label_fields(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    webhook_token = secrets.token_hex(32)
    webhook_workspace = f"webhook-alpha-{uuid4().hex}"
    settings = Settings(webhook_workspace_tokens=SecretStr(f"{webhook_token}:{webhook_workspace}"))
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    created = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers={"X-Alertmanager-Token": webhook_token},
        json={
            "workspace": "demo",
            "workspace_id": str(uuid4()),
            "alerts": [
                {
                    "status": "firing",
                    "fingerprint": f"workspace-isolation-{uuid4().hex}",
                    "labels": {
                        "alertname": "Tenant-bound alert",
                        "workspace": "secondary",
                        "workspace_id": "forged-workspace",
                    },
                }
            ],
        },
    )
    assert created.status_code == 202
    incident_id = created.json()["alerts"][0]["incident_id"]
    assert incident_id is not None

    async with session_factory() as session:
        incident = await session.get(Incident, incident_id)
        assert incident is not None
        mapped_workspace = await session.get(Workspace, incident.workspace_id)
        assert mapped_workspace is not None
        assert mapped_workspace.slug == webhook_workspace

    demo_incidents = await api_client.get("/api/v1/incidents", headers=PRIMARY)
    secondary_incidents = await api_client.get("/api/v1/incidents", headers=SECONDARY)
    assert all(row["id"] != incident_id for row in demo_incidents.json())
    assert all(row["id"] != incident_id for row in secondary_incidents.json())
