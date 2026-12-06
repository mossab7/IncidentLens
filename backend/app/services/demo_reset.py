"""Workspace-scoped reset operation for the opt-in local demo."""

from __future__ import annotations

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import workspace_for_request
from app.config import Settings, get_settings
from app.models import Investigation, Workspace
from app.rate_limits import enforce_general_limit


def _is_demo_quota_workspace_delete_race(error: IntegrityError) -> bool:
    """Match only the quota FK failure possible when a concurrent reset deletes the tenant."""
    pending: list[tuple[object, bool, bool, int]] = [(error.orig, False, False, 0)]
    visited: set[tuple[int, bool, bool]] = set()
    while pending:
        original, has_foreign_key_state, has_quota_constraint, depth = pending.pop()
        if original is None or depth > 8:
            continue
        marker = (id(original), has_foreign_key_state, has_quota_constraint)
        if marker in visited:
            continue
        visited.add(marker)

        has_foreign_key_state = has_foreign_key_state or (
            getattr(original, "sqlstate", None) == "23503"
        )
        has_quota_constraint = has_quota_constraint or (
            getattr(original, "constraint_name", None) == "workspace_rate_limits_workspace_id_fkey"
        )
        if has_foreign_key_state and has_quota_constraint:
            return True

        for attribute in ("orig", "driver_exception"):
            try:
                nested = getattr(original, attribute, None)
            except (AttributeError, ValueError):
                continue
            if isinstance(nested, BaseException):
                pending.append((nested, has_foreign_key_state, has_quota_constraint, depth + 1))
    return False


async def reset_demo_workspace(
    session: AsyncSession,
    credentials: HTTPAuthorizationCredentials | None,
    *,
    settings: Settings | None = None,
) -> dict[str, object]:
    settings = settings or get_settings()
    if not settings.demo_mode or settings.security_mode != "development":
        raise HTTPException(status_code=404, detail="demo workspace not found")
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="valid bearer token required")

    identity = settings.user_identity_tokens().get(credentials.credentials)
    if identity is None:
        raise HTTPException(status_code=401, detail="valid bearer token required")
    workspace_slug, role = identity

    # Keep the established behavior that valid but underprivileged or wrong-tenant
    # requests consume their workspace's ordinary request quota before denial.
    if role != "owner":
        await workspace_for_request(credentials, session)
        raise HTTPException(status_code=403, detail="workspace role does not permit this action")
    if workspace_slug != settings.demo_workspace_slug:
        await workspace_for_request(credentials, session)
        raise HTTPException(status_code=404, detail="demo workspace not found")

    workspace_id = await session.scalar(
        select(Workspace.id).where(Workspace.slug == settings.demo_workspace_slug)
    )
    if workspace_id is None:
        return {"reset": True, "workspace": settings.demo_workspace_slug}

    try:
        # Quota writes commit before row locking, matching other API dependencies.
        # A parallel successful reset can delete the workspace between lookup
        # and this upsert; only its named FK violation is an idempotent race.
        await enforce_general_limit(session, workspace_id)
    except IntegrityError as error:
        if not _is_demo_quota_workspace_delete_race(error):
            raise
        await session.rollback()
        current_workspace_id = await session.scalar(
            select(Workspace.id).where(Workspace.slug == settings.demo_workspace_slug)
        )
        if current_workspace_id is None:
            return {"reset": True, "workspace": settings.demo_workspace_slug}
        raise

    # Investigation creation locks this same tenant row after its quota commit.
    # The lock makes the active-work check and deletion linearize against it.
    locked_workspace_id = await session.scalar(
        select(Workspace.id).where(Workspace.id == workspace_id).with_for_update()
    )
    if locked_workspace_id is None:
        return {"reset": True, "workspace": settings.demo_workspace_slug}

    active_count = await session.scalar(
        select(func.count(Investigation.id)).where(
            Investigation.workspace_id == workspace_id,
            Investigation.status.in_(("queued", "running")),
        )
    )
    if active_count:
        raise HTTPException(status_code=409, detail="demo workspace has active investigations")

    await session.execute(delete(Workspace).where(Workspace.id == workspace_id))
    await session.commit()
    return {"reset": True, "workspace": settings.demo_workspace_slug}
