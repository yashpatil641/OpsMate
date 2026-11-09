from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class ServiceHealthSummary(BaseModel):
    healthy: int
    degraded: int
    unhealthy: int
    unknown: int


class RecentConversationItem(BaseModel):
    id: UUID
    title: str
    updated_at: datetime


class ProjectOverviewResponse(BaseModel):
    project_id: UUID
    project_name: str
    project_slug: str
    logs_last_24h: int
    error_logs_last_24h: int
    service_count: int
    health_summary: ServiceHealthSummary
    indexed_documents_count: int
    ready_documents_count: int
    recent_conversations: list[RecentConversationItem]
    llm_configured: bool
    llm_provider: str
    llm_model: str
