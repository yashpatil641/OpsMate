from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class LogEventInput(BaseModel):
    service: str = Field(min_length=1, max_length=120)
    timestamp: datetime | str | None = None
    level: str = Field(default="INFO", min_length=1, max_length=32)
    message: str = Field(min_length=1, max_length=16000)
    trace_id: str | None = Field(default=None, max_length=128)
    attributes: dict[str, Any] = Field(default_factory=dict)


class LogIngestBatchRequest(BaseModel):
    events: list[LogEventInput] = Field(min_length=1, max_length=200)


class LogIngestRowError(BaseModel):
    index: int
    error: str


class LogIngestResponse(BaseModel):
    accepted: int
    rejected: int
    errors: list[LogIngestRowError] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class LogRecordResponse(BaseModel):
    id: UUID
    project_id: UUID
    service_id: UUID | None
    service_name: str
    timestamp: datetime
    level: str
    message: str
    trace_id: str | None
    attributes: dict[str, Any]
    source_name: str
    ingested_at: datetime


class LogListResponse(BaseModel):
    items: list[LogRecordResponse]
    total: int
    limit: int
    offset: int
