import secrets
from collections.abc import Iterator

import pytest
from app import auth, main
from app.config import Settings
from pydantic import SecretStr

USER_DEMO = secrets.token_hex(32)
USER_OTHER = secrets.token_hex(32)
WEBHOOK_OTHER = secrets.token_hex(32)


@pytest.fixture(autouse=True)
def production_credentials(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    settings = Settings(
        security_mode="production",
        dev_workspace_tokens="",
        dev_workspace_role_tokens="",
        workspace_tokens=SecretStr(f"{USER_DEMO}:demo,{USER_OTHER}:other"),
        webhook_workspace_tokens=SecretStr(f"{WEBHOOK_OTHER}:other"),
    )
    settings.validate_security_configuration()
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    yield


@pytest.mark.anyio
async def test_production_http_auth_and_workspace_selection(api_client) -> None:
    missing = await api_client.get("/api/v1/incidents")
    malformed = await api_client.get(
        "/api/v1/incidents", headers={"Authorization": "Basic invalid"}
    )
    unknown = await api_client.get(
        "/api/v1/incidents", headers={"Authorization": "Bearer unknown-token"}
    )
    assert [missing.status_code, malformed.status_code, unknown.status_code] == [401, 401, 401]

    created = await api_client.post(
        "/api/v1/incidents",
        headers={
            "Authorization": f"Bearer {USER_DEMO}",
            "X-Workspace-Slug": "other",
        },
        json={"title": "Tenant A", "workspace_id": "other"},
    )
    assert created.status_code == 201

    other = await api_client.get(
        "/api/v1/incidents", headers={"Authorization": f"Bearer {USER_OTHER}"}
    )
    assert other.status_code == 200
    assert other.json() == []

    cross_workspace = await api_client.get(
        f"/api/v1/incidents/{created.json()['id']}",
        headers={"Authorization": f"Bearer {USER_OTHER}"},
    )
    assert cross_workspace.status_code == 404


@pytest.mark.anyio
async def test_alertmanager_token_mapping_overrides_payload_workspace(api_client) -> None:
    response = await api_client.post(
        "/api/v1/webhooks/alertmanager",
        headers={"X-Alertmanager-Token": WEBHOOK_OTHER},
        json={
            "workspace": "demo",
            "workspace_id": "forged-workspace",
            "alerts": [
                {
                    "status": "firing",
                    "fingerprint": "auth-test-tenant-boundary",
                    "labels": {"alertname": "Tenant-bound alert"},
                }
            ],
        },
    )
    assert response.status_code == 202
    incident_id = response.json()["alerts"][0]["incident_id"]

    other_incidents = await api_client.get(
        "/api/v1/incidents", headers={"Authorization": f"Bearer {USER_OTHER}"}
    )
    demo_incidents = await api_client.get(
        "/api/v1/incidents", headers={"Authorization": f"Bearer {USER_DEMO}"}
    )
    assert [item["id"] for item in other_incidents.json()] == [incident_id]
    assert demo_incidents.json() == []
