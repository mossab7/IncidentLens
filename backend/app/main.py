import asyncio
import json
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.cors import CORSMiddleware

from app.auth import (
    bearer,
    expensive_workspace_for_request,
    require_roles,
    workspace_for_request,
    workspace_role_for_request,
)
from app.chat_api import router as chat_router
from app.config import cors_allowed_origins, get_settings
from app.db import SessionLocal, get_session
from app.knowledge.embeddings import configured_embedding
from app.knowledge.ingestion import ingest_document
from app.knowledge.retrieval import MAX_QUERY_CHARS, MAX_TOP_K, hybrid_search
from app.middleware import RequestBodyLimit
from app.models import (
    MAX_FINGERPRINT_LENGTH,
    Incident,
    Investigation,
    InvestigationEvent,
    KnowledgeSource,
    Workspace,
)
from app.providers.grafana import configured_grafana
from app.providers.http import ProviderError
from app.rate_limits import enforce_workspace_limits
from app.schemas import (
    DemoResetRequest,
    IncidentCreate,
    IncidentOut,
    InvestigationHistoryItem,
    InvestigationHistoryPage,
    InvestigationOut,
    KnowledgeChunkOut,
    KnowledgeIngest,
    KnowledgeSourceOut,
)
from app.services.demo_reset import reset_demo_workspace as reset_demo_workspace_service
from app.services.incidents import apply_alert
from app.services.incidents import get_incident as get_workspace_incident

REQUESTS = Counter("incidentlens_api_requests_total", "API requests", ["route", "method", "status"])
LATENCY = Histogram("incidentlens_api_request_duration_seconds", "API request latency", ["route"])
METRIC_METHODS = frozenset(
    {"CONNECT", "DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT", "TRACE"}
)


def metric_method_label(method: str) -> str:
    normalized = method.upper()
    return normalized if normalized in METRIC_METHODS else "OTHER"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    get_settings().validate_security_configuration()
    yield


app = FastAPI(title="IncidentLens", version="0.1.0", lifespan=lifespan)
app.add_middleware(RequestBodyLimit)
_cors_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_allowed_origins(_cors_settings),
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "Last-Event-ID"],
)
app.include_router(chat_router)


@app.middleware("http")
async def correlation_and_metrics(request: Request, call_next: RequestResponseEndpoint) -> Response:
    correlation_id = request.headers.get("X-Correlation-ID", secrets.token_hex(12))
    started = asyncio.get_running_loop().time()
    response = await call_next(request)
    route = request.scope.get("route")
    route_label = getattr(route, "path", None)
    if not isinstance(route_label, str) or not route_label.startswith("/"):
        route_label = "unmatched"
    LATENCY.labels(route_label).observe(asyncio.get_running_loop().time() - started)
    response.headers["X-Correlation-ID"] = correlation_id
    REQUESTS.labels(
        route_label, metric_method_label(request.method), str(response.status_code)
    ).inc()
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


@app.get("/api/v1/session")
async def session_identity(
    workspace: Workspace = Depends(workspace_for_request),
    role: str = Depends(workspace_role_for_request),
) -> dict[str, str]:
    """Return the workspace and role derived from the bearer credential."""
    return {"workspace": workspace.slug, "role": role}


@app.get("/api/v1/monitoring/dashboard")
async def self_monitoring_dashboard(
    workspace: Workspace = Depends(workspace_for_request),
) -> dict[str, dict[str, str]]:
    provider = configured_grafana(get_settings())
    if provider is None:
        raise HTTPException(status_code=503, detail="Grafana is unavailable")
    href = provider.dashboard_url(workspace.slug, "incidentlens_api")
    if href is None:
        raise HTTPException(status_code=404, detail="dashboard not available for this workspace")
    return {"dashboard": {"uid": "incidentlens_api", "title": "IncidentLens API", "href": href}}


@app.post("/api/v1/demo/reset")
async def reset_demo_workspace(
    payload: DemoResetRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Reset only the explicitly configured, owner-authorized local demo tenant."""
    settings = get_settings()
    if payload.confirm != "RESET_DEMO_WORKSPACE":  # pragma: no cover - schema boundary
        raise HTTPException(status_code=422, detail="demo reset confirmation is invalid")
    return await reset_demo_workspace_service(session, credentials, settings=settings)


@app.post("/api/v1/incidents", response_model=IncidentOut, status_code=201)
async def create_incident(
    payload: IncidentCreate,
    workspace: Workspace = Depends(require_roles("responder", "owner")),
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


@app.get("/api/v1/incidents/{incident_id}", response_model=IncidentOut)
async def get_incident(
    incident_id: UUID,
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> Incident:
    return await get_workspace_incident(session, workspace.id, incident_id)


@app.get(
    "/api/v1/incidents/{incident_id}/investigations",
    response_model=InvestigationHistoryPage,
)
async def list_incident_investigations(
    incident_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    before_created_at: datetime | None = None,
    before_id: UUID | None = None,
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> InvestigationHistoryPage:
    await get_workspace_incident(session, workspace.id, incident_id)
    if (before_created_at is None) != (before_id is None):
        raise HTTPException(status_code=422, detail="both cursor fields are required")

    statement = select(Investigation).where(
        Investigation.incident_id == incident_id,
        Investigation.workspace_id == workspace.id,
    )
    if before_created_at is not None and before_id is not None:
        statement = statement.where(
            or_(
                Investigation.created_at < before_created_at,
                and_(
                    Investigation.created_at == before_created_at,
                    Investigation.id < before_id,
                ),
            )
        )
    rows = list(
        (
            await session.scalars(
                statement.order_by(Investigation.created_at.desc(), Investigation.id.desc()).limit(
                    limit + 1
                )
            )
        ).all()
    )
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_before_created_at: datetime | None = None
    next_before_id: UUID | None = None
    if has_more and page_rows:
        next_before_created_at = page_rows[-1].created_at
        next_before_id = page_rows[-1].id
    return InvestigationHistoryPage(
        items=[InvestigationHistoryItem.model_validate(row) for row in page_rows],
        next_before_created_at=next_before_created_at,
        next_before_id=next_before_id,
    )


@app.get("/api/v1/incidents/{incident_id}/grafana/dashboards")
async def grafana_dashboards(
    incident_id: UUID,
    q: str | None = Query(default=None, max_length=100),
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    incident = await get_workspace_incident(session, workspace.id, incident_id)
    provider = configured_grafana(get_settings())
    if provider is None:
        raise HTTPException(status_code=503, detail="Grafana is unavailable")
    try:
        dashboards = await provider.search(workspace.slug, q or "", incident.labels)
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail="Grafana is unavailable") from exc
    return {"dashboards": dashboards}


@app.post("/api/v1/knowledge/sources", response_model=KnowledgeSourceOut, status_code=201)
async def ingest_knowledge_source(
    payload: KnowledgeIngest,
    workspace: Workspace = Depends(require_roles("owner", expensive=True)),
    session: AsyncSession = Depends(get_session),
) -> KnowledgeSource:
    try:
        provider = configured_embedding(get_settings())
        return await ingest_document(
            session,
            workspace.id,
            title=payload.title,
            content=payload.content,
            source_uri=payload.source_uri,
            author=payload.author,
            license=payload.license,
            embedding_provider=provider,
        )
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail="Embedding provider is unavailable") from exc


@app.get("/api/v1/knowledge/search", response_model=list[KnowledgeChunkOut])
async def search_knowledge(
    q: str = Query(min_length=1, max_length=MAX_QUERY_CHARS),
    top_k: int = Query(default=5, ge=1, le=MAX_TOP_K),
    workspace: Workspace = Depends(expensive_workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> list[KnowledgeChunkOut]:
    try:
        provider = configured_embedding(get_settings())
        results = await hybrid_search(
            session,
            workspace.id,
            q,
            top_k=top_k,
            embedding_provider=provider,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail="Embedding provider is unavailable") from exc
    return [KnowledgeChunkOut(**result.__dict__) for result in results]


@app.post("/api/v1/incidents/{incident_id}/resolve", response_model=IncidentOut)
async def resolve_incident(
    incident_id: UUID,
    workspace: Workspace = Depends(require_roles("responder", "owner")),
    session: AsyncSession = Depends(get_session),
) -> Incident:
    incident = await get_workspace_incident(session, workspace.id, incident_id)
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
    workspace: Workspace = Depends(require_roles("responder", "owner", expensive=True)),
    session: AsyncSession = Depends(get_session),
) -> Investigation:
    locked_workspace_id = await session.scalar(
        select(Workspace.id).where(Workspace.id == workspace.id).with_for_update()
    )
    if locked_workspace_id is None:
        raise HTTPException(status_code=404, detail="incident not found")
    await get_workspace_incident(session, workspace.id, incident_id)
    active_count = await session.scalar(
        select(func.count(Investigation.id)).where(
            Investigation.workspace_id == workspace.id,
            Investigation.status.in_(("queued", "running")),
        )
    )
    if (active_count or 0) >= 8:
        raise HTTPException(
            status_code=429,
            detail="workspace investigation capacity reached",
            headers={"Retry-After": "5"},
        )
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
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    workspace: Workspace = Depends(workspace_for_request),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    await get_investigation(investigation_id, workspace, session)
    if after < 0:
        raise HTTPException(status_code=400, detail="after must be non-negative")
    if last_event_id is not None:
        try:
            cursor = int(last_event_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=400, detail="Last-Event-ID must be a non-negative integer"
            ) from exc
        if cursor < 0:
            raise HTTPException(
                status_code=400, detail="Last-Event-ID must be a non-negative integer"
            )
    else:
        cursor = after

    async def stream() -> AsyncIterator[str]:
        nonlocal cursor
        while True:
            async with SessionLocal() as event_session:
                events = list(
                    (
                        await event_session.scalars(
                            select(InvestigationEvent)
                            .join(
                                Investigation,
                                Investigation.id == InvestigationEvent.investigation_id,
                            )
                            .where(
                                InvestigationEvent.investigation_id == investigation_id,
                                InvestigationEvent.id > cursor,
                                Investigation.workspace_id == workspace.id,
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
    settings = get_settings()
    workspace_slug = (
        settings.alertmanager_workspace_tokens().get(x_alertmanager_token)
        if x_alertmanager_token is not None
        else None
    )
    if workspace_slug is None:
        raise HTTPException(status_code=401, detail="invalid webhook token")
    workspace = await session.scalar(select(Workspace).where(Workspace.slug == workspace_slug))
    if workspace is None:
        await session.execute(
            insert(Workspace)
            .values(slug=workspace_slug)
            .on_conflict_do_nothing(index_elements=[Workspace.slug])
        )
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == workspace_slug))
        if workspace is None:  # pragma: no cover - PostgreSQL insert/select invariant
            raise HTTPException(status_code=500, detail="workspace creation failed")
    await enforce_workspace_limits(session, workspace.id, ("alertmanager",))

    # Authenticated attempts consume quota before payload validation; validate the
    # entire batch before applying any alerts so a rejected batch has no writes.
    alerts = payload.get("alerts", [])
    if not isinstance(alerts, list):
        raise HTTPException(status_code=422, detail="alerts must be a list")
    if len(alerts) > 100:
        raise HTTPException(status_code=422, detail="at most 100 alerts are allowed")
    validated_alerts: list[dict[str, object]] = []
    for raw_alert in alerts:
        if not isinstance(raw_alert, dict):
            raise HTTPException(status_code=422, detail="each alert must be an object")
        if "fingerprint" in raw_alert and raw_alert["fingerprint"] is not None:
            fingerprint = raw_alert["fingerprint"]
            if not isinstance(fingerprint, str):
                raise HTTPException(status_code=422, detail="alert fingerprint must be a string")
            if len(fingerprint) > MAX_FINGERPRINT_LENGTH:
                raise HTTPException(
                    status_code=422,
                    detail=f"alert fingerprint must be at most {MAX_FINGERPRINT_LENGTH} characters",
                )
        raw_labels = raw_alert.get("labels", {})
        if not isinstance(raw_labels, dict):
            raise HTTPException(status_code=422, detail="alert labels must be an object")
        if len(raw_labels) > 64:
            raise HTTPException(status_code=422, detail="at most 64 labels per alert are allowed")
        label_bytes = 0
        for key, value in raw_labels.items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise HTTPException(
                    status_code=422, detail="alert label keys and values must be strings"
                )
            key_bytes = len(key.encode("utf-8"))
            value_bytes = len(value.encode("utf-8"))
            if key_bytes > 128 or value_bytes > 512:
                raise HTTPException(status_code=422, detail="alert label exceeds byte limit")
            label_bytes += key_bytes + value_bytes
        if label_bytes > 16_384:
            raise HTTPException(status_code=422, detail="alert label bytes exceed per-alert limit")
        validated_alerts.append(raw_alert)

    results: list[dict[str, object]] = []
    for raw_alert in validated_alerts:
        alert = dict(raw_alert)
        alert.setdefault("status", payload.get("status", "firing"))
        incident, deduplicated, resolved = await apply_alert(session, workspace.id, alert)
        results.append(
            {
                "incident_id": str(incident.id) if incident else None,
                "deduplicated": deduplicated,
                "resolved": resolved,
            }
        )
    await session.commit()
    return {"alerts": results}
