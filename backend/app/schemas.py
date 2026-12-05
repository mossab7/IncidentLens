from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class IncidentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    severity: Literal["info", "warning", "critical"] = "warning"
    labels: dict[str, str] = Field(default_factory=dict)


class DemoResetRequest(BaseModel):
    confirm: Literal["RESET_DEMO_WORKSPACE"]

    model_config = {"extra": "forbid"}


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


class InvestigationHistoryItem(BaseModel):
    id: UUID
    incident_id: UUID
    status: str
    tool_calls: int
    finding: dict[str, object] | None
    created_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class InvestigationHistoryPage(BaseModel):
    items: list[InvestigationHistoryItem]
    next_before_created_at: datetime | None
    next_before_id: UUID | None


class KnowledgeIngest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=1, max_length=500_000)
    source_uri: str | None = Field(default=None, max_length=2048)
    author: str | None = Field(default=None, max_length=240)
    license: str | None = Field(default=None, max_length=120)


class KnowledgeSourceOut(BaseModel):
    id: UUID
    title: str
    source_uri: str | None
    author: str | None
    license: str | None
    content_hash: str

    model_config = {"from_attributes": True}


class KnowledgeChunkOut(BaseModel):
    chunk_id: UUID
    source_id: UUID
    title: str
    source_uri: str | None
    author: str | None
    license: str | None
    heading: str | None
    content: str
    embedding_model: str
    embedding_version: str
    score: float


class ChatTurnCreate(BaseModel):
    client_turn_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=4000)


class ChatTurnOut(BaseModel):
    id: UUID
    client_turn_id: str
    status: str
    assistant_text: str | None
    evidence_ids: list[str]
    failure_code: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatEvidenceOut(BaseModel):
    id: UUID
    tool: str
    provenance: str
    captured_at: datetime
    content: dict[str, object]

    model_config = {"from_attributes": True}
