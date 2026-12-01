import uuid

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
    workspace_slug = settings.user_workspace_tokens().get(credentials.credentials)
    if workspace_slug is None:
        raise HTTPException(status_code=401, detail="valid bearer token required")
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
