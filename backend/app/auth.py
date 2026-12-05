import uuid
from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.models import Workspace
from app.rate_limits import enforce_expensive_limits, enforce_general_limit

bearer = HTTPBearer(auto_error=False)


async def _resolve_workspace(
    credentials: HTTPAuthorizationCredentials | None,
    session: AsyncSession,
) -> Workspace:
    settings = get_settings()
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="valid bearer token required")
    identity = settings.user_identity_tokens().get(credentials.credentials)
    if identity is None:
        raise HTTPException(status_code=401, detail="valid bearer token required")
    workspace_slug, _role = identity
    workspace = await session.scalar(select(Workspace).where(Workspace.slug == workspace_slug))
    if workspace is None:
        await session.execute(
            insert(Workspace)
            .values(id=uuid.uuid4(), slug=workspace_slug)
            .on_conflict_do_nothing(index_elements=[Workspace.slug])
        )
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == workspace_slug))
        if workspace is None:  # pragma: no cover - PostgreSQL insert/select invariant
            raise HTTPException(status_code=500, detail="workspace creation failed")
    return workspace


async def _resolve_role(credentials: HTTPAuthorizationCredentials | None) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="valid bearer token required")
    identity = get_settings().user_identity_tokens().get(credentials.credentials)
    if identity is None:
        raise HTTPException(status_code=401, detail="valid bearer token required")
    return identity[1]


def require_roles(
    *allowed_roles: str, expensive: bool = False
) -> Callable[..., Awaitable[Workspace]]:
    """Resolve identity and charge workspace quota before role-denial responses."""

    async def dependency(
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        session: AsyncSession = Depends(get_session),
    ) -> Workspace:
        workspace = await _resolve_workspace(credentials, session)
        role = await _resolve_role(credentials)
        if role not in allowed_roles:
            # Valid but underprivileged credentials still consume the shared
            # workspace request budget; otherwise denied writes bypass limits.
            await enforce_general_limit(session, workspace.id)
            raise HTTPException(
                status_code=403, detail="workspace role does not permit this action"
            )
        if expensive:
            await enforce_expensive_limits(session, workspace.id)
        else:
            await enforce_general_limit(session, workspace.id)
        return workspace

    return dependency


async def workspace_role_for_request(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer),
) -> str:
    return await _resolve_role(credentials)


async def workspace_for_request(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    session: AsyncSession = Depends(get_session),
) -> Workspace:
    workspace = await _resolve_workspace(credentials, session)
    await enforce_general_limit(session, workspace.id)
    return workspace


async def expensive_workspace_for_request(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    session: AsyncSession = Depends(get_session),
) -> Workspace:
    workspace = await _resolve_workspace(credentials, session)
    await enforce_expensive_limits(session, workspace.id)
    return workspace
