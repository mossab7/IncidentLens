"""Durable, workspace-authorized investigation chat turn processing."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.chat import ConfiguredChatResponder, DeterministicChatResponder
from app.config import get_settings
from app.db import SessionLocal
from app.models import ChatEvent, ChatTurn, Evidence, Investigation
from app.providers.http import ProviderError

_CITATION = re.compile(r"\[evidence:([^\]]+)\]")
_LOGGER = logging.getLogger(__name__)
_INSUFFICIENCY_ANSWERS = (
    re.compile(
        r"^(?:the )?(?:available )?(?:evidence|data) (?:is|are) insufficient"
        r"(?: to (?:establish|support|determine|confirm) (?:a )?"
        r"(?:finding|conclusion|root cause|claim))?[.!]?$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^insufficient (?:evidence|data)"
        r"(?: to (?:establish|support|determine|confirm) (?:a )?"
        r"(?:finding|conclusion|root cause|claim))?[.!]?$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:there is|we have) (?:not enough|insufficient) (?:supporting )?(?:evidence|data)"
        r"(?: to (?:establish|support|determine|confirm) (?:a )?"
        r"(?:finding|conclusion|root cause|claim))?[.!]?$",
        re.IGNORECASE,
    ),
)


class CitationValidationError(ValueError):
    pass


def body_hash(message: str) -> str:
    return hashlib.sha256(message.encode("utf-8")).hexdigest()


def validate_citations(answer: str, allowed_ids: set[str]) -> list[str]:
    cited = _CITATION.findall(answer)
    if any(value not in allowed_ids for value in cited):
        raise CitationValidationError(
            "assistant cited evidence outside the authorized investigation"
        )
    if not cited and not any(
        pattern.fullmatch(answer.strip()) for pattern in _INSUFFICIENCY_ANSWERS
    ):
        raise CitationValidationError(
            "assistant conclusion must cite authorized evidence or state evidence insufficiency"
        )
    return list(dict.fromkeys(cited))


async def queue_turn(
    session: AsyncSession,
    workspace_id: UUID,
    investigation_id: UUID,
    client_turn_id: str,
    message: str,
) -> tuple[ChatTurn, bool]:
    investigation = await session.scalar(
        select(Investigation).where(
            Investigation.id == investigation_id,
            Investigation.workspace_id == workspace_id,
        )
    )
    if investigation is None:
        raise LookupError("investigation not found")
    # Serialize per-workspace capacity and idempotency checks across API replicas.
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(workspace_id)))))
    digest = body_hash(message)
    existing = await session.scalar(
        select(ChatTurn).where(
            ChatTurn.workspace_id == workspace_id,
            ChatTurn.investigation_id == investigation_id,
            ChatTurn.client_turn_id == client_turn_id,
        )
    )
    if existing is not None:
        if existing.request_hash != digest:
            raise RuntimeError("idempotency conflict")
        return existing, False
    settings = get_settings()
    total_turns = int(
        await session.scalar(
            select(func.count(ChatTurn.id)).where(
                ChatTurn.workspace_id == workspace_id,
                ChatTurn.investigation_id == investigation_id,
            )
        )
        or 0
    )
    if total_turns >= settings.chat_max_turns_per_investigation:
        raise OverflowError("investigation chat turn limit reached")
    active = int(
        await session.scalar(
            select(func.count(ChatTurn.id)).where(
                ChatTurn.workspace_id == workspace_id,
                ChatTurn.status.in_(["queued", "running"]),
            )
        )
        or 0
    )
    if active >= settings.chat_max_active_workspace:
        raise OverflowError("workspace chat capacity reached")
    turn = ChatTurn(
        workspace_id=workspace_id,
        investigation_id=investigation_id,
        client_turn_id=client_turn_id,
        request_hash=digest,
        user_text=message,
        status="queued",
        evidence_ids=[],
    )
    session.add(turn)
    try:
        await session.flush()
        session.add(
            ChatEvent(
                turn_id=turn.id,
                workspace_id=workspace_id,
                kind="queued",
                data={"turn_id": str(turn.id)},
            )
        )
        await session.commit()
        await session.refresh(turn)
    except IntegrityError:
        await session.rollback()
        concurrent = await session.scalar(
            select(ChatTurn).where(
                ChatTurn.workspace_id == workspace_id,
                ChatTurn.investigation_id == investigation_id,
                ChatTurn.client_turn_id == client_turn_id,
            )
        )
        if concurrent is None:
            raise
        if concurrent.request_hash != digest:
            raise RuntimeError("idempotency conflict") from None
        return concurrent, False
    return turn, True


async def _finalize_chat_turn(
    turn_id: UUID,
    workspace_id: UUID,
    claim_token: UUID,
    terminal: str,
    failure_code: str | None,
    answer: str,
    chunks: list[str],
    cited_ids: list[str],
    *,
    cancellation: bool = False,
) -> bool:
    async with SessionLocal() as session:
        if cancellation:
            # Client cancellation alone does not guarantee the driver has
            # unwound a blocked PostgreSQL operation. Bound server-side waits.
            await session.execute(text("SET LOCAL lock_timeout = '750ms'"))
            await session.execute(text("SET LOCAL statement_timeout = '2500ms'"))
        result = await session.execute(
            update(ChatTurn)
            .where(
                ChatTurn.id == turn_id,
                ChatTurn.workspace_id == workspace_id,
                ChatTurn.status == "running",
                ChatTurn.claim_token == claim_token,
            )
            .values(
                status=terminal,
                completed_at=datetime.now(UTC),
                failure_code=failure_code,
                assistant_text=answer if terminal == "completed" else None,
                evidence_ids=cited_ids if terminal == "completed" else [],
            )
            .execution_options(synchronize_session=False)
            .returning(ChatTurn.id)
        )
        if result.scalar_one_or_none() is None:
            return True
        if terminal == "completed":
            session.add_all(
                ChatEvent(
                    turn_id=turn_id,
                    workspace_id=workspace_id,
                    kind="delta",
                    data={"text": chunk},
                )
                for chunk in chunks
                if chunk
            )
            kind = "completed"
            data: dict[str, object] = {
                "text": answer,
                "evidence_ids": cited_ids,
            }
        else:
            kind = "failed"
            data = {"code": failure_code or "generation_failed"}
        session.add(
            ChatEvent(
                turn_id=turn_id,
                workspace_id=workspace_id,
                kind=kind,
                data=data,
            )
        )
        await session.commit()
    return True


async def _finalize_cancelled_chat_turn(
    turn_id: UUID,
    workspace_id: UUID,
    claim_token: UUID,
) -> bool:
    """Retry persistence in this task so session cleanup is never detached."""
    deadline = asyncio.get_running_loop().time() + 5.0
    caller = asyncio.current_task()
    while True:
        if asyncio.get_running_loop().time() >= deadline:
            return False
        try:
            return await _finalize_chat_turn(
                turn_id,
                workspace_id,
                claim_token,
                "failed",
                "cancelled",
                "",
                [],
                [],
                cancellation=True,
            )
        except asyncio.CancelledError:
            if caller is None:
                raise
            caller.uncancel()
        except Exception:
            # A server-side lock/statement timeout rolls back the transaction.
            # Do not claim success; lease-based recovery can reclaim the turn.
            _LOGGER.warning("Chat cancellation finalization failed; claim remains reclaimable")
            return False


async def process_chat_one() -> bool:
    """Claim and generate one durable turn, independent of any HTTP subscriber."""
    settings = get_settings()
    # A lease exceeds the maximum permitted generation deadline with room for
    # database finalization. A worker restarted after a crash can reclaim turns
    # only after the previous bounded generation must have expired.
    lease_seconds = min(max(settings.chat_timeout_seconds, 0.1), 120) + 30
    stale_before_dt = datetime.now(UTC) - timedelta(seconds=lease_seconds)
    turn_id: UUID | None = None
    workspace_id: UUID | None = None
    investigation_id: UUID | None = None
    claim_token: UUID | None = None
    answer = ""
    terminal = "completed"
    failure_code: str | None = None
    chunks: list[str] = []
    cited_ids: list[str] = []

    try:
        async with SessionLocal() as session:
            turn = await session.scalar(
                select(ChatTurn)
                .where(
                    or_(
                        ChatTurn.status == "queued",
                        and_(
                            ChatTurn.status == "running",
                            or_(
                                ChatTurn.started_at.is_(None),
                                ChatTurn.started_at < stale_before_dt,
                            ),
                        ),
                    )
                )
                .order_by(ChatTurn.created_at, ChatTurn.id)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if turn is None:
                return False
            turn_id = turn.id
            workspace_id = turn.workspace_id
            investigation_id = turn.investigation_id
            claim_token = uuid4()
            turn.claim_generation += 1
            turn.claim_token = claim_token
            turn.status = "running"
            turn.started_at = datetime.now(UTC)
            await session.commit()

        async with SessionLocal() as session:
            investigation = await session.scalar(
                select(Investigation).where(
                    Investigation.id == investigation_id,
                    Investigation.workspace_id == workspace_id,
                )
            )
            evidence = list(
                (
                    await session.scalars(
                        select(Evidence)
                        .where(
                            Evidence.investigation_id == investigation_id,
                            Evidence.workspace_id == workspace_id,
                        )
                        .order_by(Evidence.captured_at, Evidence.id)
                    )
                ).all()
            )
            active_turn = await session.scalar(
                select(ChatTurn).where(
                    ChatTurn.id == turn_id,
                    ChatTurn.workspace_id == workspace_id,
                    ChatTurn.status == "running",
                    ChatTurn.claim_token == claim_token,
                )
            )
            if active_turn is None or investigation is None:
                return True
            message = active_turn.user_text
            finding = investigation.finding or {}
            evidence_context = [
                {
                    "id": str(item.id),
                    "tool": item.tool,
                    "provenance": item.provenance,
                    "captured_at": item.captured_at.isoformat() if item.captured_at else "",
                    "content": item.content,
                }
                for item in evidence
            ]
            allowed_ids = {str(item.id) for item in evidence}
        context = json.dumps(
            {"finding": finding, "evidence": evidence_context},
            ensure_ascii=False,
            separators=(",", ":"),
        )

        try:
            if not 0.1 <= settings.chat_timeout_seconds <= 120:
                raise ProviderError("invalid_configuration", "Chat timeout is outside safe bounds")
            if not 1 <= settings.chat_max_output_bytes <= 16_000:
                raise ProviderError(
                    "invalid_configuration", "Chat output limit is outside safe bounds"
                )
            if not 0 <= settings.chat_deterministic_chunk_delay_seconds <= 1:
                raise ProviderError("invalid_configuration", "Deterministic chat pacing is invalid")
            if len(context.encode("utf-8")) > settings.decision_max_context_bytes:
                raise ProviderError("context_too_large", "Chat evidence context exceeded limit")
            responder = (
                DeterministicChatResponder(settings.chat_deterministic_chunk_delay_seconds)
                if settings.chat_provider_mode == "deterministic"
                else ConfiguredChatResponder(settings)
            )
            async with asyncio.timeout(settings.chat_timeout_seconds):
                async for delta in responder.stream(context, message):
                    answer += delta
                    if len(answer.encode("utf-8")) > min(settings.chat_max_output_bytes, 16_000):
                        raise ProviderError("output_too_large", "Chat answer exceeded output limit")
                    chunks.append(delta)
            cited_ids = validate_citations(answer, allowed_ids)
        except TimeoutError:
            terminal, failure_code = "failed", "timeout"
        except ProviderError as exc:
            terminal, failure_code = "failed", exc.code
        except CitationValidationError:
            terminal, failure_code = "failed", "invalid_citation"
        except ValueError:
            terminal, failure_code = "failed", "invalid_configuration"
        except Exception:
            terminal, failure_code = "failed", "generation_failed"
    except asyncio.CancelledError:
        # Cancellation can arrive at any await after the claim commit, including
        # session context-manager exit before responder setup. Finalize only this
        # exact claim; if commit did not persist or a newer worker reclaimed it,
        # the fenced update below matches no row.
        if turn_id is None or workspace_id is None or claim_token is None:
            raise
        terminal, failure_code = "failed", "cancelled"
        answer, chunks, cited_ids = "", [], []

    if turn_id is None or workspace_id is None or claim_token is None:
        return False

    try:
        return await _finalize_chat_turn(
            turn_id,
            workspace_id,
            claim_token,
            terminal,
            failure_code,
            answer,
            chunks,
            cited_ids,
            cancellation=terminal == "failed" and failure_code == "cancelled",
        )
    except asyncio.CancelledError:
        # If cancellation interrupted finalization, retry the conditional update
        # as a failed turn. A completed or newer claim will not match the fence.
        return await _finalize_cancelled_chat_turn(turn_id, workspace_id, claim_token)
