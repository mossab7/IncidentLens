from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MetricsInput(StrictInput):
    labels: dict[str, str] = Field(default_factory=dict, max_length=16)

    @field_validator("labels")
    @classmethod
    def bounded_labels(cls, labels: dict[str, str]) -> dict[str, str]:
        if any(not key or len(key) > 128 or len(value) > 128 for key, value in labels.items()):
            raise ValueError("metric labels exceed limits")
        return labels


class LogsInput(MetricsInput):
    since_seconds: int = Field(default=300, ge=1, le=3600)


class KnowledgeInput(StrictInput):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)


class ToolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: Literal["query_metrics", "query_logs", "search_knowledge"]
    arguments: dict[str, object]
