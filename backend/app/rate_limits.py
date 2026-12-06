"""Atomic PostgreSQL-backed fixed-window admission counters."""

from __future__ import annotations

import math
from datetime import timedelta
from typing import cast
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import case, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import WorkspaceRateLimit

LIMITS = {"general": 120, "expensive": 20, "alertmanager": 60}
WINDOW = timedelta(minutes=1)


async def enforce_workspace_limits(
    session: AsyncSession, workspace_id: UUID, route_classes: tuple[str, ...]
) -> None:
    """Consume all applicable classes atomically and reject after persisting usage.

    Each upsert locks its unique `(workspace, route_class)` row. Counts saturate at
    one over quota so repeated rejected traffic cannot grow the stored counter.
    """
    exceeded: list[tuple[str, float]] = []
    for route_class in route_classes:
        limit = LIMITS[route_class]
        current_window = func.date_trunc("minute", func.clock_timestamp())
        statement = insert(WorkspaceRateLimit).values(
            workspace_id=workspace_id,
            route_class=route_class,
            window_started_at=current_window,
            request_count=1,
        )
        starts_new_window = (
            WorkspaceRateLimit.window_started_at < statement.excluded.window_started_at
        )
        statement = statement.on_conflict_do_update(
            index_elements=[WorkspaceRateLimit.workspace_id, WorkspaceRateLimit.route_class],
            set_={
                "window_started_at": case(
                    (starts_new_window, statement.excluded.window_started_at),
                    else_=WorkspaceRateLimit.window_started_at,
                ),
                "request_count": case(
                    (starts_new_window, 1),
                    (
                        WorkspaceRateLimit.request_count < limit + 1,
                        WorkspaceRateLimit.request_count + 1,
                    ),
                    else_=limit + 1,
                ),
            },
        )
        retry_seconds = func.greatest(
            1,
            func.ceil(
                func.extract(
                    "epoch",
                    WorkspaceRateLimit.window_started_at + WINDOW - func.clock_timestamp(),
                )
            ),
        )
        result = await session.execute(
            statement.returning(
                WorkspaceRateLimit.request_count,
                retry_seconds.label("retry_after"),
            )
        )
        request_count, retry_after = cast(tuple[int, float], result.one())
        if request_count > limit:
            exceeded.append((route_class, retry_after))

    # Persist valid workspace creation and both applicable counters together.
    await session.commit()
    if exceeded:
        _, retry_after = max(exceeded, key=lambda item: item[1])
        raise HTTPException(
            status_code=429,
            detail="request limit exceeded",
            headers={"Retry-After": str(max(1, math.ceil(retry_after)))},
        )


async def enforce_general_limit(session: AsyncSession, workspace_id: UUID) -> None:
    await enforce_workspace_limits(session, workspace_id, ("general",))


async def enforce_expensive_limits(session: AsyncSession, workspace_id: UUID) -> None:
    await enforce_workspace_limits(session, workspace_id, ("general", "expensive"))
