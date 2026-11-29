import uuid

from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.models import Workspace

bearer = HTTPBearer(auto_error=False)


async def workspace_for_request(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    session: AsyncSession = Depends(get_session),
) -> Workspace:
    settings = get_settings()
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or credentials.credentials != settings.dev_owner_token
    ):
        raise HTTPException(status_code=401, detail="valid bearer token required")
    workspace = await session.scalar(
        select(Workspace).where(Workspace.slug == settings.workspace_slug)
    )
    if workspace is None:
        workspace = Workspace(id=uuid.uuid4(), slug=settings.workspace_slug)
        session.add(workspace)
        await session.commit()
        await session.refresh(workspace)
    return workspace
