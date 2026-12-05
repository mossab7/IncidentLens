"""Workspace-authorized HTTP API for persisted investigation chat turns."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_roles, workspace_for_request
from app.chat_service import queue_turn
from app.db import SessionLocal, get_session
from app.models import ChatEvent, ChatTurn, Evidence, Workspace
from app.schemas import ChatEvidenceOut, ChatTurnCreate, ChatTurnOut

router = APIRouter(prefix="/api/v1/investigations/{investigation_id}/chat", tags=["chat"])


@router.get("/evidence/{evidence_id}", response_model=ChatEvidenceOut)
async def cited_evidence(
    investigation_id: UUID,
    evidence_id: UUID,
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> ChatEvidenceOut:
    evidence = await session.scalar(
        select(Evidence).where(
            Evidence.id == evidence_id,
            Evidence.investigation_id == investigation_id,
            Evidence.workspace_id == workspace.id,
        )
    )
    if evidence is None:
        raise HTTPException(status_code=404, detail="evidence not found")
    return ChatEvidenceOut.model_validate(evidence)


@router.post("/turns", response_model=ChatTurnOut, status_code=202)
async def create_turn(
    investigation_id: UUID,
    payload: ChatTurnCreate,
    workspace: Workspace = Depends(require_roles("responder", "owner", expensive=True)),
    session: AsyncSession = Depends(get_session),
) -> ChatTurnOut:
    if len(payload.message.encode("utf-8")) > 4000:
        raise HTTPException(status_code=422, detail="message exceeds 4000 UTF-8 bytes")
    try:
        turn, created = await queue_turn(
            session,
            workspace.id,
            investigation_id,
            payload.client_turn_id,
            payload.message,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="investigation not found") from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=409, detail="client_turn_id was used for a different message"
        ) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    del created  # Both new and idempotent requests identify the same durable turn.
    return ChatTurnOut.model_validate(turn)


@router.get("/turns/{turn_id}/events")
async def turn_events(
    investigation_id: UUID,
    turn_id: UUID,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    turn = await session.scalar(
        select(ChatTurn).where(
            ChatTurn.id == turn_id,
            ChatTurn.investigation_id == investigation_id,
            ChatTurn.workspace_id == workspace.id,
        )
    )
    if turn is None:
        raise HTTPException(status_code=404, detail="chat turn not found")
    if last_event_id is None:
        cursor = 0
    else:
        if not last_event_id.isascii() or not last_event_id.isdecimal():
            raise HTTPException(status_code=400, detail="Last-Event-ID must be non-negative")
        cursor = int(last_event_id)
        if cursor > 2_147_483_647:
            raise HTTPException(status_code=400, detail="Last-Event-ID must be non-negative")

    async def stream() -> AsyncIterator[str]:
        nonlocal cursor
        while True:
            async with SessionLocal() as event_session:
                events = list(
                    (
                        await event_session.scalars(
                            select(ChatEvent)
                            .where(
                                ChatEvent.turn_id == turn_id,
                                ChatEvent.workspace_id == workspace.id,
                                ChatEvent.id > cursor,
                            )
                            .order_by(ChatEvent.id)
                        )
                    ).all()
                )
                current = await event_session.scalar(
                    select(ChatTurn.status).where(
                        ChatTurn.id == turn_id, ChatTurn.workspace_id == workspace.id
                    )
                )
                pending_terminal = False
                if current in {"completed", "failed"} and not events:
                    pending_terminal = (
                        await event_session.scalar(
                            select(ChatEvent.id)
                            .where(
                                ChatEvent.turn_id == turn_id,
                                ChatEvent.workspace_id == workspace.id,
                                ChatEvent.id > cursor,
                            )
                            .limit(1)
                        )
                    ) is not None
            for event in events:
                cursor = event.id
                yield f"id: {event.id}\nevent: {event.kind}\ndata: {json.dumps(event.data)}\n\n"
            if current in {"completed", "failed"} and not events and not pending_terminal:
                break
            yield ": keepalive\n\n"
            await asyncio.sleep(0.25)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
