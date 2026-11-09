import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import String, cast, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.permissions import ProjectContext
from app.db.models import LogEntry, Service


@dataclass(frozen=True)
class LogRecord:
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


class LogProvider(Protocol):
    async def search_logs(
        self,
        *,
        project_context: ProjectContext,
        service: Service | None,
        query: str | None,
        levels: list[str] | None,
        since: datetime,
        limit: int,
    ) -> list[LogRecord]: ...


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_search_terms(query: str) -> list[str]:
    """Split safe keyword queries (supporting simple 'OR' clauses) into bounded literal tokens."""
    cleaned = query.strip()
    if not cleaned:
        return []
    parts = [p.strip() for p in re.split(r"\s+OR\s+", cleaned, flags=re.IGNORECASE) if p.strip()]
    return parts[:5]


class PostgresLogProvider:
    """Canonical PostgreSQL-backed LogProvider using strict parameterized SQLAlchemy queries."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def search_logs(
        self,
        *,
        project_context: ProjectContext,
        service: Service | None,
        query: str | None,
        levels: list[str] | None,
        since: datetime,
        limit: int,
    ) -> list[LogRecord]:
        stmt = select(LogEntry).where(
            LogEntry.project_id == project_context.project_id,
            LogEntry.timestamp >= since,
        )

        if service is not None:
            stmt = stmt.where(
                or_(
                    LogEntry.service_id == service.id,
                    LogEntry.service_name == service.slug,
                )
            )

        if levels:
            normalized_levels = [lvl.strip().upper() for lvl in levels if lvl.strip()]
            if normalized_levels:
                stmt = stmt.where(LogEntry.level.in_(normalized_levels))

        if query:
            terms = _parse_search_terms(query)
            if terms:
                clauses = []
                for term in terms:
                    escaped = f"%{_escape_like(term)}%"
                    clauses.append(LogEntry.message.ilike(escaped, escape="\\"))
                    clauses.append(LogEntry.trace_id.ilike(escaped, escape="\\"))
                    clauses.append(cast(LogEntry.attributes, String).ilike(escaped, escape="\\"))
                stmt = stmt.where(or_(*clauses))

        stmt = stmt.order_by(desc(LogEntry.timestamp)).limit(limit)
        rows = (await self.db.execute(stmt)).scalars().all()

        return [
            LogRecord(
                id=row.id,
                project_id=row.project_id,
                service_id=row.service_id,
                service_name=row.service_name,
                timestamp=row.timestamp,
                level=row.level,
                message=row.message,
                trace_id=row.trace_id,
                attributes=row.attributes or {},
                source_name=row.source_name,
                ingested_at=row.ingested_at,
            )
            for row in rows
        ]
