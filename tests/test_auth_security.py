import asyncio
import secrets

import pytest
from app.config import Settings, cors_allowed_origins
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from starlette.middleware.cors import CORSMiddleware

USER_TOKEN = secrets.token_hex(32)
WEBHOOK_TOKEN = secrets.token_hex(32)


def _production_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "security_mode": "production",
        "dev_workspace_tokens": "",
        "dev_workspace_role_tokens": "",
        "workspace_tokens": SecretStr(USER_TOKEN + ":demo"),
        "webhook_workspace_tokens": SecretStr(WEBHOOK_TOKEN + ":demo"),
    }
    values.update(overrides)
    return Settings(**values)


def test_development_credentials_remain_available_and_secret_safe() -> None:
    settings = Settings()

    assert settings.user_workspace_tokens() == {
        "dev-owner-token": "demo",
        "dev-secondary-token": "secondary",
    }
    assert settings.alertmanager_workspace_tokens() == {"change-me-in-production": "demo"}
    assert settings.user_identity_tokens() == {
        "dev-owner-token": ("demo", "owner"),
        "dev-secondary-token": ("secondary", "owner"),
        "dev-viewer-token": ("demo", "viewer"),
        "dev-responder-token": ("demo", "responder"),
        "dev-other-viewer-token": ("secondary", "viewer"),
    }
    assert "dev-owner-token" not in repr(settings)
    assert "change-me-in-production" not in repr(settings)


def test_production_requires_distinct_strong_explicit_credential_maps() -> None:
    settings = _production_settings()
    settings.validate_security_configuration()

    assert settings.user_workspace_tokens() == {USER_TOKEN: "demo"}
    assert settings.alertmanager_workspace_tokens() == {WEBHOOK_TOKEN: "demo"}
    assert USER_TOKEN not in repr(settings)
    assert WEBHOOK_TOKEN not in repr(settings)


@pytest.mark.parametrize(
    "overrides",
    [
        {"workspace_tokens": ""},
        {"webhook_workspace_tokens": ""},
        {"dev_workspace_tokens": "dev-owner-token:demo"},
        {"workspace_tokens": "this-is-an-example-credential-string:demo"},
        {"workspace_tokens": "your-production-user-token-here-please:demo"},
        {"workspace_tokens": "a" * 64 + ":demo"},
        {"workspace_tokens": "z" * 64 + ":demo"},
        {"workspace_tokens": USER_TOKEN + ":demo," + USER_TOKEN + ":secondary"},
        {"workspace_tokens": USER_TOKEN + ":InvalidSlug"},
        {
            "workspace_tokens": USER_TOKEN + ":demo",
            "webhook_workspace_tokens": USER_TOKEN + ":demo",
        },
    ],
)
def test_production_rejects_unsafe_credential_configuration(overrides: dict[str, str]) -> None:
    settings = _production_settings(**overrides)

    with pytest.raises(ValueError, match="credential|development authentication") as error:
        settings.validate_security_configuration()

    assert USER_TOKEN not in str(error.value)
    assert "this-is-an-example-credential-string" not in str(error.value)


def test_production_accepts_generated_hex_credentials() -> None:
    token = secrets.token_hex(32)
    settings = _production_settings(
        workspace_tokens=SecretStr(f"{token}:demo"),
        webhook_workspace_tokens=SecretStr(f"{secrets.token_hex(32)}:demo"),
    )

    settings.validate_security_configuration()

    assert settings.user_workspace_tokens() == {token: "demo"}


def test_production_role_credentials_are_strong_unique_and_separate() -> None:
    viewer = secrets.token_hex(32)
    responder = secrets.token_hex(32)
    owner = secrets.token_hex(32)
    webhook = secrets.token_hex(32)
    settings = _production_settings(
        workspace_tokens=SecretStr(f"{owner}:demo"),
        workspace_role_tokens=SecretStr(f"{viewer}:demo:viewer,{responder}:demo:responder"),
        webhook_workspace_tokens=SecretStr(f"{webhook}:demo"),
    )

    settings.validate_security_configuration()

    assert settings.user_identity_tokens() == {
        owner: ("demo", "owner"),
        viewer: ("demo", "viewer"),
        responder: ("demo", "responder"),
    }
    assert owner not in repr(settings)
    assert viewer not in repr(settings)


@pytest.mark.parametrize(
    "role_tokens",
    [
        "malformed",
        f"{USER_TOKEN}:demo:administrator",
        f"{USER_TOKEN}:demo:viewer,{USER_TOKEN}:demo:responder",
        f"{USER_TOKEN}:InvalidSlug:viewer",
    ],
)
def test_production_rejects_invalid_or_duplicate_role_mappings(role_tokens: str) -> None:
    settings = _production_settings(
        workspace_role_tokens=SecretStr(role_tokens),
    )

    with pytest.raises(ValueError, match="role credential map is (malformed|invalid)") as error:
        settings.validate_security_configuration()

    assert USER_TOKEN not in str(error.value)


def test_production_rejects_conflicting_legacy_and_role_mappings() -> None:
    settings = _production_settings(
        workspace_tokens=SecretStr(f"{USER_TOKEN}:demo"),
        workspace_role_tokens=SecretStr(f"{USER_TOKEN}:demo:viewer"),
    )

    with pytest.raises(ValueError, match="legacy and role-aware"):
        settings.validate_security_configuration()


def test_production_rejects_role_credential_reused_for_alertmanager() -> None:
    role_token = secrets.token_hex(32)
    settings = _production_settings(
        workspace_role_tokens=SecretStr(f"{role_token}:demo:viewer"),
        webhook_workspace_tokens=SecretStr(f"{role_token}:demo"),
    )

    with pytest.raises(ValueError, match="user and Alertmanager"):
        settings.validate_security_configuration()


def test_demo_frontend_origin_is_exact_and_mode_scoped() -> None:
    settings = Settings(
        security_mode="development",
        demo_mode=True,
        demo_frontend_origin="http://127.0.0.1:15173",
    )
    settings.validate_security_configuration()

    assert cors_allowed_origins(settings) == [
        "http://localhost:5173",
        "http://localhost:15173",
        "http://frontend:5173",
        "http://127.0.0.1:15173",
    ]


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "http://localhost:15173",
        "http://127.0.0.1:0",
        "http://127.0.0.1:65536",
        "http://127.0.0.1:015173",
        "http://127.0.0.1:15173/path",
        "http://127.0.0.1:15173?x=1",
        "http://127.0.0.1:15173#fragment",
        "http://user@127.0.0.1:15173",
        "null",
        "https://127.0.0.1:15173",
        "file://127.0.0.1:15173",
        "http://192.168.1.2:15173",
    ],
)
def test_demo_frontend_origin_rejects_non_exact_values(origin: str) -> None:
    settings = Settings(demo_mode=True, demo_frontend_origin=origin)
    with pytest.raises(ValueError, match="demo frontend origin"):
        settings.validate_security_configuration()


@pytest.mark.parametrize(
    ("security_mode", "demo_mode"),
    [("development", False), ("production", True), ("production", False)],
)
def test_demo_frontend_origin_is_rejected_outside_development_demo(
    security_mode: str, demo_mode: bool
) -> None:
    settings = Settings(
        security_mode=security_mode,
        demo_mode=demo_mode,
        demo_frontend_origin="http://127.0.0.1:15173",
    )
    with pytest.raises(ValueError, match="demo frontend origin"):
        settings.validate_security_configuration()


@pytest.mark.parametrize(
    "origin",
    [
        "http://127.0.0.1:15174",
        "http://evil.example",
        "null",
        "http://192.168.1.2:15173",
        "https://127.0.0.1:15173",
    ],
)
def test_cors_rejects_unconfigured_demo_origins(origin: str) -> None:
    settings = Settings(
        demo_mode=True,
        demo_frontend_origin="http://127.0.0.1:15173",
    )
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_allowed_origins(settings),
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "Last-Event-ID"],
    )

    @app.get("/resource")
    async def resource() -> dict[str, str]:
        return {"status": "ok"}

    async def request_preflight() -> tuple[int, str | None]:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://api.test"
        ) as client:
            response = await client.options(
                "/resource",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "authorization",
                },
            )
            return response.status_code, response.headers.get("access-control-allow-origin")

    status, allow_origin = asyncio.run(request_preflight())
    assert status == 400
    assert allow_origin is None


def test_cors_allows_only_configured_demo_origin_and_internal_e2e_origin() -> None:
    settings = Settings(
        demo_mode=True,
        demo_frontend_origin="http://127.0.0.1:15173",
    )
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_allowed_origins(settings),
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "Last-Event-ID"],
    )

    @app.get("/resource")
    async def resource() -> dict[str, str]:
        return {"status": "ok"}

    async def preflight(origin: str) -> tuple[int, str | None]:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://api.test"
        ) as client:
            response = await client.options(
                "/resource",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "authorization",
                },
            )
            return response.status_code, response.headers.get("access-control-allow-origin")

    host_origin_status, host_origin = asyncio.run(preflight("http://127.0.0.1:15173"))
    internal_status, internal_origin = asyncio.run(preflight("http://frontend:5173"))
    assert host_origin_status == internal_status == 200
    assert host_origin == "http://127.0.0.1:15173"
    assert internal_origin == "http://frontend:5173"


@pytest.mark.parametrize(
    "token",
    [
        "0123456789abcdef" * 4,
        "0123456789abcdef" * 2 + "0123456789abcdee" + "0123456789abcdef",
        "a" * 10 + secrets.token_hex(27),
        "13579bdf02468ace" * 4,
    ],
)
def test_production_rejects_patterned_hex_credentials(token: str) -> None:
    settings = _production_settings(workspace_tokens=SecretStr(f"{token}:demo"))

    with pytest.raises(ValueError, match="credential map is invalid") as error:
        settings.validate_security_configuration()

    assert token not in str(error.value)


def test_production_startup_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import main

    monkeypatch.setattr(main, "get_settings", lambda: _production_settings(workspace_tokens=""))

    async def enter_lifespan() -> None:
        async with main.app.router.lifespan_context(main.app):
            pass

    with pytest.raises(ValueError, match="credential map"):
        asyncio.run(enter_lifespan())
