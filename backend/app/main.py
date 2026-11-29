import asyncio
import hashlib
import json
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.cors import CORSMiddleware

from app.auth import workspace_for_request
from app.config import get_settings
from app.db import SessionLocal, get_session
from app.models import AlertReceipt, Incident, Investigation, InvestigationEvent, Workspace
from app.schemas import IncidentCreate, IncidentOut, InvestigationOut

REQUESTS = Counter("incidentlens_api_requests_total", "API requests", ["route", "status"])
LATENCY = Histogram("incidentlens_api_request_duration_seconds", "API request latency", ["route"])


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield


app = FastAPI(title="IncidentLens", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def correlation_and_metrics(request: Request, call_next: RequestResponseEndpoint) -> Response:
    correlation_id = request.headers.get("X-Correlation-ID", secrets.token_hex(12))
    with LATENCY.labels(request.url.path).time():
        response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation_id
    REQUESTS.labels(request.url.path, str(response.status_code)).inc()
    return response


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
async def readyz(session: AsyncSession = Depends(get_session)) -> dict[str, str]:
    await session.execute(select(1))
    return {"status": "ready"}


@app.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/api/v1/incidents", response_model=IncidentOut, status_code=201)
async def create_incident(
    payload: IncidentCreate,
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> Incident:
    incident = Incident(workspace_id=workspace.id, **payload.model_dump())
    session.add(incident)
    await session.commit()
    await session.refresh(incident)
    return incident


@app.get("/api/v1/incidents", response_model=list[IncidentOut])
async def list_incidents(
    limit: int = 50,
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> list[Incident]:
    limit = min(max(limit, 1), 100)
    return list(
        (
            await session.scalars(
                select(Incident)
                .where(Incident.workspace_id == workspace.id)
                .order_by(Incident.created_at.desc())
                .limit(limit)
            )
        ).all()
    )


async def incident_for_workspace(
    incident_id: UUID, workspace: Workspace, session: AsyncSession
) -> Incident:
    incident = await session.scalar(
        select(Incident).where(Incident.id == incident_id, Incident.workspace_id == workspace.id)
    )
    if incident is None:
        raise HTTPException(status_code=404, detail="incident not found")
    return incident


@app.get("/api/v1/incidents/{incident_id}", response_model=IncidentOut)
async def get_incident(
    incident_id: UUID,
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> Incident:
    return await incident_for_workspace(incident_id, workspace, session)


@app.post("/api/v1/incidents/{incident_id}/resolve", response_model=IncidentOut)
async def resolve_incident(
    incident_id: UUID,
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> Incident:
    incident = await incident_for_workspace(incident_id, workspace, session)
    incident.status = "resolved"
    await session.commit()
    await session.refresh(incident)
    return incident


@app.post(
    "/api/v1/incidents/{incident_id}/investigations",
    response_model=InvestigationOut,
    status_code=202,
)
async def start_investigation(
    incident_id: UUID,
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> Investigation:
    await incident_for_workspace(incident_id, workspace, session)
    investigation = Investigation(workspace_id=workspace.id, incident_id=incident_id)
    session.add(investigation)
    await session.flush()
    session.add(
        InvestigationEvent(
            investigation_id=investigation.id,
            kind="queued",
            data={"message": "Investigation queued"},
        )
    )
    await session.commit()
    await session.refresh(investigation)
    return investigation


@app.get("/api/v1/investigations/{investigation_id}", response_model=InvestigationOut)
async def get_investigation(
    investigation_id: UUID,
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> Investigation:
    investigation = await session.scalar(
        select(Investigation).where(
            Investigation.id == investigation_id, Investigation.workspace_id == workspace.id
        )
    )
    if investigation is None:
        raise HTTPException(status_code=404, detail="investigation not found")
    return investigation


@app.get("/api/v1/investigations/{investigation_id}/events")
async def investigation_events(
    investigation_id: UUID,
    after: int = 0,
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    await get_investigation(investigation_id, workspace, session)

    async def stream() -> AsyncIterator[str]:
        cursor = after
        while True:
            async with SessionLocal() as event_session:
                events = list(
                    (
                        await event_session.scalars(
                            select(InvestigationEvent)
                            .where(
                                InvestigationEvent.investigation_id == investigation_id,
                                InvestigationEvent.id > cursor,
                            )
                            .order_by(InvestigationEvent.id)
                        )
                    ).all()
                )
            for event in events:
                cursor = event.id
                yield f"id: {event.id}\nevent: {event.kind}\ndata: {json.dumps(event.data)}\n\n"
            yield ": keepalive\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/v1/webhooks/alertmanager", status_code=202)
async def alertmanager_webhook(
    payload: dict[str, object],
    x_alertmanager_token: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    if x_alertmanager_token is None or not secrets.compare_digest(
        x_alertmanager_token, get_settings().webhook_token
    ):
        raise HTTPException(status_code=401, detail="invalid webhook token")
    workspace = await session.scalar(
        select(Workspace).where(Workspace.slug == get_settings().workspace_slug)
    )
    if workspace is None:
        workspace = Workspace(slug=get_settings().workspace_slug)
        session.add(workspace)
        await session.flush()
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    payload_hash = hashlib.sha256(encoded).hexdigest()
    existing = await session.scalar(
        select(AlertReceipt).where(
            AlertReceipt.workspace_id == workspace.id, AlertReceipt.payload_hash == payload_hash
        )
    )
    if existing:
        return {"incident_id": str(existing.incident_id), "deduplicated": True}
    alerts = payload.get("alerts", [])
    alert = alerts[0] if isinstance(alerts, list) and alerts and isinstance(alerts[0], dict) else {}
    labels = alert.get("labels", {}) if isinstance(alert, dict) else {}
    labels = {str(k): str(v) for k, v in labels.items()} if isinstance(labels, dict) else {}
    title = labels.get("alertname", "Alertmanager alert")
    severity = labels.get("severity", "warning")
    incident = Incident(
        workspace_id=workspace.id,
        title=title[:240],
        severity=severity if severity in {"info", "warning", "critical"} else "warning",
        labels=labels,
        fingerprint=payload_hash,
    )
    session.add(incident)
    await session.flush()
    session.add(
        AlertReceipt(workspace_id=workspace.id, incident_id=incident.id, payload_hash=payload_hash)
    )
    await session.commit()
    return {"incident_id": str(incident.id), "deduplicated": False}
