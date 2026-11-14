from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class ToolExecutionSummary(BaseModel):
    id: UUID
    tool_name: str
    purpose: str
    input_summary: dict[str, Any]
    status: str
    result_summary: dict[str, Any]
    duration_ms: int
    created_at: datetime


class EvidenceItem(BaseModel):
    type: str  # log | document_chunk | health_check | service_list
    id: str
    label: str
    summary: str
    timestamp: str | None = None
    service: str | None = None
    document_id: str | None = None
    document_name: str | None = None
    page_number: int | None = None
    chunk_index: int | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    role: str
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ConversationResponse(BaseModel):
    id: UUID
    project_id: UUID
    user_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse]
    tool_executions: list[ToolExecutionSummary] = Field(default_factory=list)


class SendMessageResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse
    tool_executions: list[ToolExecutionSummary]
    evidence: list[EvidenceItem]
