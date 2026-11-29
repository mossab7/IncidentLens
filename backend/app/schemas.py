from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class IncidentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    severity: Literal["info", "warning", "critical"] = "warning"
    labels: dict[str, str] = Field(default_factory=dict)


class IncidentOut(BaseModel):
    id: UUID
    title: str
    status: str
    severity: str
    labels: dict[str, str]
    created_at: datetime

    model_config = {"from_attributes": True}


class InvestigationOut(BaseModel):
    id: UUID
    incident_id: UUID
    status: str
    tool_calls: int
    finding: dict[str, object] | None

    model_config = {"from_attributes": True}
