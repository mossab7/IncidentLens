"""Unit coverage for role-aware demo reset boundaries and deletion races."""

from __future__ import annotations

from unittest.mock import AsyncMock
from uuid import uuid4

import asyncpg
import pytest
from app.config import Settings
from app.models import Workspace
from app.services import demo_reset
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import SecretStr
from sqlalchemy.dialects.postgresql.asyncpg import AsyncAdapt_asyncpg_dbapi
from sqlalchemy.exc import IntegrityError, OperationalError


def settings() -> Settings:
    return Settings(
        demo_mode=True,
        demo_workspace_slug="demo",
        dev_workspace_tokens=SecretStr("demo-owner-token:demo,secondary-owner-token:secondary"),
        dev_workspace_role_tokens=SecretStr(
            "demo-responder-token:demo:responder,demo-viewer-token:demo:viewer"
        ),
    )


def credentials(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


async def allow_ordinary_request(_credentials, _session):
    return Workspace(id=uuid4(), slug="demo")


@pytest.mark.anyio
async def test_reset_is_disabled_before_database_access() -> None:
    session = AsyncMock()
    with pytest.raises(HTTPException) as rejected:
        await demo_reset.reset_demo_workspace(
            session,
            credentials("demo-owner-token"),
            settings=Settings(demo_mode=False),
        )
    assert rejected.value.status_code == 404
    session.scalar.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "supplied", [None, HTTPAuthorizationCredentials(scheme="Bearer", credentials="unknown")]
)
async def test_reset_requires_a_configured_bearer_identity(supplied) -> None:
    session = AsyncMock()
    with pytest.raises(HTTPException) as rejected:
        await demo_reset.reset_demo_workspace(session, supplied, settings=settings())
    assert rejected.value.status_code == 401
    session.scalar.assert_not_awaited()


@pytest.mark.anyio
async def test_responder_and_other_workspace_owner_are_denied_after_quota(monkeypatch) -> None:
    session = AsyncMock()
    ordinary_request = AsyncMock(side_effect=allow_ordinary_request)
    monkeypatch.setattr(demo_reset, "workspace_for_request", ordinary_request)

    with pytest.raises(HTTPException) as underprivileged:
        await demo_reset.reset_demo_workspace(
            session, credentials("demo-responder-token"), settings=settings()
        )
    assert underprivileged.value.status_code == 403
    with pytest.raises(HTTPException) as wrong_workspace:
        await demo_reset.reset_demo_workspace(
            session, credentials("secondary-owner-token"), settings=settings()
        )
    assert wrong_workspace.value.status_code == 404
    assert ordinary_request.await_count == 2
    session.scalar.assert_not_awaited()


@pytest.mark.anyio
async def test_missing_demo_workspace_is_idempotent_without_recreating_it(monkeypatch) -> None:
    session = AsyncMock()
    session.scalar.return_value = None
    quota = AsyncMock()
    monkeypatch.setattr(demo_reset, "enforce_general_limit", quota)

    result = await demo_reset.reset_demo_workspace(
        session, credentials("demo-owner-token"), settings=settings()
    )

    assert result == {"reset": True, "workspace": "demo"}
    session.scalar.assert_awaited_once()
    quota.assert_not_awaited()
    session.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_concurrent_reset_that_loses_workspace_lock_is_idempotent(monkeypatch) -> None:
    workspace_id = uuid4()
    session = AsyncMock()
    session.scalar.side_effect = [workspace_id, None]
    quota = AsyncMock()
    monkeypatch.setattr(demo_reset, "enforce_general_limit", quota)

    result = await demo_reset.reset_demo_workspace(
        session, credentials("demo-owner-token"), settings=settings()
    )

    assert result == {"reset": True, "workspace": "demo"}
    quota.assert_awaited_once_with(session, workspace_id)
    assert session.scalar.await_count == 2
    assert "FOR UPDATE" in str(session.scalar.await_args_list[1].args[0])
    session.execute.assert_not_awaited()


def fk_race_error(
    *, sqlstate: str = "23503", constraint_name: str = "workspace_rate_limits_workspace_id_fkey"
) -> IntegrityError:
    exception_types = {
        "23503": asyncpg.ForeignKeyViolationError,
        "23505": asyncpg.UniqueViolationError,
    }
    driver_error = exception_types[sqlstate]("simulated driver error")
    driver_error.constraint_name = constraint_name
    adapted_error = AsyncAdapt_asyncpg_dbapi.IntegrityError("asyncpg adapter", driver_error)
    return IntegrityError(
        "quota upsert",
        {},
        adapted_error,
    )


@pytest.mark.anyio
async def test_known_quota_fk_race_is_success_only_if_workspace_disappeared(monkeypatch) -> None:
    workspace_id = uuid4()
    session = AsyncMock()
    session.scalar.side_effect = [workspace_id, None]
    quota = AsyncMock(side_effect=fk_race_error())
    monkeypatch.setattr(demo_reset, "enforce_general_limit", quota)

    result = await demo_reset.reset_demo_workspace(
        session, credentials("demo-owner-token"), settings=settings()
    )

    assert result == {"reset": True, "workspace": "demo"}
    session.rollback.assert_awaited_once()
    assert session.scalar.await_count == 2
    session.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_known_quota_fk_race_is_reraised_if_workspace_still_exists(monkeypatch) -> None:
    workspace_id = uuid4()
    error = fk_race_error()
    session = AsyncMock()
    session.scalar.side_effect = [workspace_id, workspace_id]
    monkeypatch.setattr(demo_reset, "enforce_general_limit", AsyncMock(side_effect=error))

    with pytest.raises(IntegrityError) as raised:
        await demo_reset.reset_demo_workspace(
            session, credentials("demo-owner-token"), settings=settings()
        )

    assert raised.value is error
    session.rollback.assert_awaited_once()
    session.execute.assert_not_awaited()


@pytest.mark.parametrize(
    "error",
    [
        fk_race_error(constraint_name="incidents_workspace_id_fkey"),
        fk_race_error(sqlstate="23505"),
        IntegrityError("quota upsert", {}, RuntimeError("other constraint")),
    ],
)
def test_only_exact_asyncpg_fk_error_is_matched(error: IntegrityError) -> None:
    assert demo_reset._is_demo_quota_workspace_delete_race(fk_race_error())
    assert not demo_reset._is_demo_quota_workspace_delete_race(error)


@pytest.mark.anyio
async def test_unrelated_integrity_and_database_errors_are_never_swallowed(monkeypatch) -> None:
    workspace_id = uuid4()
    unrelated = IntegrityError("quota upsert", {}, RuntimeError("other constraint"))
    session = AsyncMock()
    session.scalar.return_value = workspace_id
    monkeypatch.setattr(demo_reset, "enforce_general_limit", AsyncMock(side_effect=unrelated))

    with pytest.raises(IntegrityError) as raised:
        await demo_reset.reset_demo_workspace(
            session, credentials("demo-owner-token"), settings=settings()
        )
    assert raised.value is unrelated
    session.rollback.assert_not_awaited()

    database_error = OperationalError("quota upsert", {}, RuntimeError("database down"))
    monkeypatch.setattr(demo_reset, "enforce_general_limit", AsyncMock(side_effect=database_error))
    with pytest.raises(OperationalError) as raised_database:
        await demo_reset.reset_demo_workspace(
            session, credentials("demo-owner-token"), settings=settings()
        )
    assert raised_database.value is database_error


@pytest.mark.anyio
async def test_active_investigation_blocks_workspace_deletion(monkeypatch) -> None:
    workspace_id = uuid4()
    session = AsyncMock()
    session.scalar.side_effect = [workspace_id, workspace_id, 1]
    monkeypatch.setattr(demo_reset, "enforce_general_limit", AsyncMock())

    with pytest.raises(HTTPException) as rejected:
        await demo_reset.reset_demo_workspace(
            session, credentials("demo-owner-token"), settings=settings()
        )

    assert rejected.value.status_code == 409
    session.execute.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.anyio
async def test_idle_demo_workspace_is_deleted_after_owner_quota(monkeypatch) -> None:
    workspace_id = uuid4()
    session = AsyncMock()
    session.scalar.side_effect = [workspace_id, workspace_id, 0]
    quota = AsyncMock()
    monkeypatch.setattr(demo_reset, "enforce_general_limit", quota)

    result = await demo_reset.reset_demo_workspace(
        session, credentials("demo-owner-token"), settings=settings()
    )

    assert result == {"reset": True, "workspace": "demo"}
    quota.assert_awaited_once_with(session, workspace_id)
    assert session.execute.await_count == 1
    session.commit.assert_awaited_once()
