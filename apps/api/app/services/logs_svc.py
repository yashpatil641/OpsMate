import json
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import String, cast, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.permissions import ProjectContext
from app.core.security import redact_dict, redact_secrets
from app.db.base import utcnow
from app.db.models import LogEntry, Service
from app.providers.logs import LogRecord, PostgresLogProvider, _escape_like, _parse_search_terms
from app.schemas.log import LogEventInput, LogIngestResponse, LogIngestRowError

ALLOWED_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
LEVEL_ALIASES = {
    "WARN": "WARNING",
    "ERR": "ERROR",
    "FATAL": "CRITICAL",
    "TRACE": "DEBUG",
}
MAX_ATTRIBUTES_BYTES = 32768

# Simple per-key sliding-window rate limiter (60s window) for MVP ingestion
_INGEST_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def check_ingest_rate_limit(key_id: str, max_per_minute: int) -> None:
    now = time.monotonic()
    bucket = _INGEST_RATE_BUCKETS[key_id]
    cutoff = now - 60.0
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= max_per_minute:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Ingestion rate limit exceeded. Please slow down and retry.",
        )
    bucket.append(now)


def normalize_level(raw_level: str) -> tuple[str, str | None]:
    upper = raw_level.strip().upper()
    if upper in ALLOWED_LEVELS:
        return upper, None
    if upper in LEVEL_ALIASES:
        return LEVEL_ALIASES[upper], upper
    return "INFO", raw_level.strip()[:32]


def parse_event_timestamp(raw_ts: datetime | str | None) -> datetime:
    if raw_ts is None:
        return utcnow()
    if isinstance(raw_ts, datetime):
        return raw_ts.astimezone(UTC) if raw_ts.tzinfo else raw_ts.replace(tzinfo=UTC)
    text = str(raw_ts).strip()
    if not text:
        return utcnow()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


async def ingest_logs_service(
    ctx: ProjectContext,
    db: AsyncSession,
    events: list[LogEventInput],
    *,
    source_name: str = "http",
) -> LogIngestResponse:
    if not events:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No log events provided.",
        )
    if len(events) > 500:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Batch size exceeds maximum limit of 500 events.",
        )

    services = (
        await db.execute(select(Service).where(Service.project_id == ctx.project_id))
    ).scalars().all()
    service_by_key: dict[str, Service] = {}
    for svc in services:
        service_by_key[svc.slug.lower()] = svc
        service_by_key[svc.name.lower()] = svc

    accepted = 0
    rejected = 0
    errors: list[LogIngestRowError] = []
    warnings: list[str] = []
    redacted_secret_count = 0

    for idx, evt in enumerate(events):
        svc_key = evt.service.strip().lower()
        svc = service_by_key.get(svc_key)
        if not svc:
            rejected += 1
            errors.append(
                LogIngestRowError(
                    index=idx,
                    error=f"Unknown service '{evt.service}' for this project.",
                )
            )
            continue

        try:
            ts = parse_event_timestamp(evt.timestamp)
        except ValueError:
            rejected += 1
            errors.append(LogIngestRowError(index=idx, error="Invalid ISO-8601 timestamp."))
            continue

        attrs_serialized = json.dumps(evt.attributes or {}, default=str)
        if len(attrs_serialized.encode("utf-8")) > MAX_ATTRIBUTES_BYTES:
            rejected += 1
            errors.append(
                LogIngestRowError(
                    index=idx,
                    error=f"Attributes exceed maximum size ({MAX_ATTRIBUTES_BYTES} bytes).",
                )
            )
            continue

        level, orig_level = normalize_level(evt.level)
        cleaned_msg, found_secret = redact_secrets(evt.message.strip())
        if found_secret:
            redacted_secret_count += 1
        cleaned_attrs = redact_dict(evt.attributes or {})
        if orig_level:
            cleaned_attrs["original_level"] = orig_level

        entry = LogEntry(
            project_id=ctx.project_id,
            service_id=svc.id,
            service_name=svc.slug,
            timestamp=ts,
            level=level,
            message=cleaned_msg,
            trace_id=evt.trace_id.strip()[:128] if evt.trace_id else None,
            attributes=cleaned_attrs,
            source_name=source_name,
        )
        db.add(entry)
        accepted += 1

    if accepted > 0:
        await db.commit()

    if redacted_secret_count > 0:
        warnings.append(
            f"Redacted secret-like patterns in {redacted_secret_count} ingested log event(s)."
        )

    return LogIngestResponse(
        accepted=accepted,
        rejected=rejected,
        errors=errors[:50],
        warnings=warnings,
    )


async def search_logs_service(
    ctx: ProjectContext,
    db: AsyncSession,
    *,
    service: str | None = None,
    query: str | None = None,
    levels: list[str] | None = None,
    minutes: int = 1440,
    limit: int = 30,
) -> tuple[list[LogRecord], Service | None]:
    """Canonical log search shared across UI, internal agent, and MCP server."""
    bounded_minutes = max(1, min(minutes, 10080))
    bounded_limit = max(1, min(limit, 50))
    since = utcnow() - timedelta(minutes=bounded_minutes)

    resolved_service: Service | None = None
    if service and service.strip():
        ident = service.strip().lower()
        resolved_service = (
            await db.execute(
                select(Service).where(
                    Service.project_id == ctx.project_id,
                    (Service.slug == ident) | (Service.name.ilike(ident)),
                )
            )
        ).scalar_one_or_none()
        if resolved_service is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Service '{service}' is not registered in this project.",
            )

    provider = PostgresLogProvider(db)
    records = await provider.search_logs(
        project_context=ctx,
        service=resolved_service,
        query=query,
        levels=levels,
        since=since,
        limit=bounded_limit,
    )
    return records, resolved_service


async def list_logs_paginated(
    ctx: ProjectContext,
    db: AsyncSession,
    *,
    service: str | None = None,
    level: str | None = None,
    query: str | None = None,
    minutes: int = 10080,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[LogEntry], int]:
    bounded_limit = max(1, min(limit, 200))
    bounded_offset = max(0, offset)
    since = utcnow() - timedelta(minutes=max(1, min(minutes, 43200)))

    filters = [
        LogEntry.project_id == ctx.project_id,
        LogEntry.timestamp >= since,
    ]
    if service and service.strip():
        ident = service.strip().lower()
        svc = (
            await db.execute(
                select(Service).where(
                    Service.project_id == ctx.project_id,
                    (Service.slug == ident) | (Service.name.ilike(ident)),
                )
            )
        ).scalar_one_or_none()
        if svc:
            filters.append(or_(LogEntry.service_id == svc.id, LogEntry.service_name == svc.slug))
        else:
            filters.append(LogEntry.service_name == ident)

    if level and level.strip():
        filters.append(LogEntry.level == level.strip().upper())

    if query and query.strip():
        terms = _parse_search_terms(query)
        if terms:
            clauses = []
            for term in terms:
                escaped = f"%{_escape_like(term)}%"
                clauses.append(LogEntry.message.ilike(escaped, escape="\\"))
                clauses.append(LogEntry.trace_id.ilike(escaped, escape="\\"))
                clauses.append(cast(LogEntry.attributes, String).ilike(escaped, escape="\\"))
            filters.append(or_(*clauses))

    total = (
        await db.execute(select(func.count(LogEntry.id)).where(*filters))
    ).scalar_one()

    rows = (
        await db.execute(
            select(LogEntry)
            .where(*filters)
            .order_by(desc(LogEntry.timestamp))
            .limit(bounded_limit)
            .offset(bounded_offset)
        )
    ).scalars().all()
    return list(rows), int(total)


async def get_log_by_id(
    ctx: ProjectContext,
    db: AsyncSession,
    log_id: uuid.UUID,
) -> LogEntry:
    entry = (
        await db.execute(
            select(LogEntry).where(
                LogEntry.id == log_id,
                LogEntry.project_id == ctx.project_id,
            )
        )
    ).scalar_one_or_none()
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Log entry not found.")
    return entry
