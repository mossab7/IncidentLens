import hashlib
import json
from collections.abc import Mapping
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AlertReceipt, Incident, IncidentEvent


async def get_incident(session: AsyncSession, workspace_id: UUID, incident_id: UUID) -> Incident:
    incident = await session.scalar(
        select(Incident).where(Incident.id == incident_id, Incident.workspace_id == workspace_id)
    )
    if incident is None:
        raise HTTPException(status_code=404, detail="incident not found")
    return incident


def _hash(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def normalize_alert(raw: object) -> tuple[str, dict[str, str], str, str, str]:
    alert: Mapping[str, object] = raw if isinstance(raw, dict) else {}
    raw_labels = alert.get("labels")
    labels = (
        {str(key): str(value) for key, value in raw_labels.items()}
        if isinstance(raw_labels, dict)
        else {}
    )
    alert_key = str(alert.get("fingerprint") or _hash(labels))
    status = str(alert.get("status", "firing"))
    # Alertmanager's fingerprint plus state/timestamps constitutes delivery identity.
    source_key = _hash(
        {
            "key": alert_key,
            "status": status,
            "startsAt": alert.get("startsAt"),
            "endsAt": alert.get("endsAt"),
        }
    )
    return alert_key, labels, status, source_key, _hash(alert)


async def apply_alert(
    session: AsyncSession, workspace_id: UUID, raw_alert: object
) -> tuple[Incident | None, bool, bool]:
    """Apply one alert under a transaction-scoped advisory lock.

    Returns incident, deduplicated, resolved. The lock serializes each workspace/key
    lifecycle while the partial unique index remains the durable concurrency backstop.
    """
    alert_key, labels, status, source_key, payload_hash = normalize_alert(raw_alert)
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"{workspace_id}:{alert_key}"},
    )
    receipt = await session.scalar(
        select(AlertReceipt).where(
            AlertReceipt.workspace_id == workspace_id, AlertReceipt.source_key == source_key
        )
    )
    if receipt is not None:
        return await session.get(Incident, receipt.incident_id), True, status == "resolved"
    incident = await session.scalar(
        select(Incident)
        .where(
            Incident.workspace_id == workspace_id,
            Incident.fingerprint == alert_key,
            Incident.status != "resolved",
        )
        .order_by(Incident.created_at.desc())
    )
    if status == "resolved":
        if incident is not None:
            incident.status = "resolved"
            session.add(
                IncidentEvent(
                    workspace_id=workspace_id,
                    incident_id=incident.id,
                    kind="alert_resolved",
                    data={"alert_key": alert_key},
                )
            )
        # Resolved alerts without an open lifecycle are durable, successful no-ops.
        if incident is not None:
            session.add(
                AlertReceipt(
                    workspace_id=workspace_id,
                    incident_id=incident.id,
                    payload_hash=payload_hash,
                    source_key=source_key,
                )
            )
        return incident, False, True
    if incident is None:
        severity = labels.get("severity", "warning")
        incident = Incident(
            workspace_id=workspace_id,
            title=labels.get("alertname", "Alertmanager alert")[:240],
            severity=severity if severity in {"info", "warning", "critical"} else "warning",
            labels=labels,
            fingerprint=alert_key,
        )
        session.add(incident)
        await session.flush()
    session.add(
        AlertReceipt(
            workspace_id=workspace_id,
            incident_id=incident.id,
            payload_hash=payload_hash,
            source_key=source_key,
        )
    )
    return incident, False, False
