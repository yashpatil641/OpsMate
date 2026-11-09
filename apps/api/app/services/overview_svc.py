from datetime import timedelta

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.permissions import ProjectContext
from app.core.config import Settings
from app.db.base import utcnow
from app.db.models import Conversation, Document, LogEntry, Service
from app.providers.llm import is_llm_configured
from app.schemas.overview import (
    ProjectOverviewResponse,
    RecentConversationItem,
    ServiceHealthSummary,
)


async def get_project_overview_service(
    ctx: ProjectContext,
    db: AsyncSession,
    settings: Settings,
) -> ProjectOverviewResponse:
    since_24h = utcnow() - timedelta(hours=24)

    logs_last_24h = (
        await db.execute(
            select(func.count(LogEntry.id)).where(
                LogEntry.project_id == ctx.project_id,
                LogEntry.timestamp >= since_24h,
            )
        )
    ).scalar_one()

    error_logs_last_24h = (
        await db.execute(
            select(func.count(LogEntry.id)).where(
                LogEntry.project_id == ctx.project_id,
                LogEntry.timestamp >= since_24h,
                LogEntry.level.in_(["ERROR", "CRITICAL"]),
            )
        )
    ).scalar_one()

    services = (
        await db.execute(select(Service).where(Service.project_id == ctx.project_id))
    ).scalars().all()
    counts = {"healthy": 0, "degraded": 0, "unhealthy": 0, "unknown": 0}
    for svc in services:
        st = svc.last_health_status if svc.last_health_status in counts else "unknown"
        counts[st] += 1

    total_docs = (
        await db.execute(
            select(func.count(Document.id)).where(Document.project_id == ctx.project_id)
        )
    ).scalar_one()
    ready_docs = (
        await db.execute(
            select(func.count(Document.id)).where(
                Document.project_id == ctx.project_id,
                Document.status == "ready",
            )
        )
    ).scalar_one()

    convs = (
        await db.execute(
            select(Conversation)
            .where(Conversation.project_id == ctx.project_id)
            .order_by(desc(Conversation.updated_at))
            .limit(5)
        )
    ).scalars().all()

    return ProjectOverviewResponse(
        project_id=ctx.project_id,
        project_name=ctx.project_name,
        project_slug=ctx.project_slug,
        logs_last_24h=int(logs_last_24h),
        error_logs_last_24h=int(error_logs_last_24h),
        service_count=len(services),
        health_summary=ServiceHealthSummary(**counts),
        indexed_documents_count=int(total_docs),
        ready_documents_count=int(ready_docs),
        recent_conversations=[
            RecentConversationItem(id=c.id, title=c.title, updated_at=c.updated_at) for c in convs
        ],
        llm_configured=is_llm_configured(settings),
        llm_provider=settings.llm_provider,
        llm_model=settings.llm_model,
    )
