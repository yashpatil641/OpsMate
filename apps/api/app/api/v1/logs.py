import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_project_member, resolve_ingestion_key_context
from app.auth.permissions import ProjectContext
from app.core.config import Settings, get_settings
from app.db.models import LogEntry
from app.db.session import get_db
from app.schemas.log import (
    LogEventInput,
    LogIngestResponse,
    LogIngestRowError,
    LogListResponse,
    LogRecordResponse,
)
from app.services.logs_svc import (
    check_ingest_rate_limit,
    get_log_by_id,
    ingest_logs_service,
    list_logs_paginated,
)

router = APIRouter(tags=["logs"])


def _to_log_response(entry: LogEntry) -> LogRecordResponse:
    return LogRecordResponse(
        id=entry.id,
        project_id=entry.project_id,
        service_id=entry.service_id,
        service_name=entry.service_name,
        timestamp=entry.timestamp,
        level=entry.level,
        message=entry.message,
        trace_id=entry.trace_id,
        attributes=entry.attributes or {},
        source_name=entry.source_name,
        ingested_at=entry.ingested_at,
    )


def _parse_events_payload(raw_items: list[Any]) -> tuple[list[LogEventInput], list[LogIngestRowError]]:
    valid: list[LogEventInput] = []
    errors: list[LogIngestRowError] = []
    for idx, item in enumerate(raw_items):
        try:
            valid.append(LogEventInput.model_validate(item))
        except ValidationError as exc:
            errors.append(LogIngestRowError(index=idx, error=str(exc.errors()[0]["msg"])))
    return valid, errors


@router.post("/ingest/logs", response_model=LogIngestResponse)
async def ingest_logs_http(
    request: Request,
    ctx: ProjectContext = Depends(resolve_ingestion_key_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LogIngestResponse:
    check_ingest_rate_limit(str(ctx.token_id), settings.ingest_rate_limit_per_minute)
    body_bytes = await request.body()
    if len(body_bytes) > 2 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Ingestion payload exceeds 2 MB limit.",
        )
    try:
        payload = json.loads(body_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload."
        ) from exc

    if isinstance(payload, dict) and "events" in payload and isinstance(payload["events"], list):
        raw_items = payload["events"]
    elif isinstance(payload, list):
        raw_items = payload
    elif isinstance(payload, dict):
        raw_items = [payload]
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Expected a log event object, an array of events, or {'events': [...]}.",
        )

    valid, row_errors = _parse_events_payload(raw_items)
    if not valid and row_errors:
        return LogIngestResponse(accepted=0, rejected=len(row_errors), errors=row_errors[:50])

    result = await ingest_logs_service(ctx, db, valid, source_name="http")
    if row_errors:
        result.rejected += len(row_errors)
        result.errors = (row_errors + result.errors)[:50]
    return result


@router.post("/projects/{project_id}/logs/import", response_model=LogIngestResponse)
async def import_logs_bulk(
    request: Request,
    file: UploadFile | None = File(default=None),
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
) -> LogIngestResponse:
    raw_items: list[Any] = []
    if file is not None:
        raw_bytes = await file.read()
        if len(raw_bytes) > 5 * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Import file exceeds 5 MB limit.",
            )
        text = raw_bytes.decode("utf-8", errors="replace").strip()
        if not text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded log file is empty."
            )
        if text.startswith("[") or text.startswith("{"):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    raw_items = parsed
                elif isinstance(parsed, dict) and isinstance(parsed.get("events"), list):
                    raw_items = parsed["events"]
                elif isinstance(parsed, dict):
                    raw_items = [parsed]
            except json.JSONDecodeError:
                # Fallback to NDJSON parsing
                raw_items = []
        if not raw_items:
            row_errors: list[LogIngestRowError] = []
            for idx, line in enumerate(text.splitlines()):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    raw_items.append(json.loads(stripped))
                except json.JSONDecodeError:
                    row_errors.append(
                        LogIngestRowError(index=idx, error="Invalid JSON line in NDJSON file.")
                    )
            valid, parse_errs = _parse_events_payload(raw_items)
            all_errs = row_errors + parse_errs
            if not valid:
                return LogIngestResponse(accepted=0, rejected=len(all_errs), errors=all_errs[:50])
            res = await ingest_logs_service(ctx, db, valid, source_name="bulk_upload")
            res.rejected += len(all_errs)
            res.errors = (all_errs + res.errors)[:50]
            return res
    else:
        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Provide a JSON file or JSON body."
            ) from exc
        if isinstance(payload, list):
            raw_items = payload
        elif isinstance(payload, dict) and isinstance(payload.get("events"), list):
            raw_items = payload["events"]
        elif isinstance(payload, dict):
            raw_items = [payload]
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON import payload."
            )

    valid, row_errors = _parse_events_payload(raw_items)
    if not valid and row_errors:
        return LogIngestResponse(accepted=0, rejected=len(row_errors), errors=row_errors[:50])
    res = await ingest_logs_service(ctx, db, valid, source_name="bulk_upload")
    if row_errors:
        res.rejected += len(row_errors)
        res.errors = (row_errors + res.errors)[:50]
    return res


@router.get("/projects/{project_id}/logs", response_model=LogListResponse)
async def list_project_logs(
    service: str | None = Query(default=None),
    level: str | None = Query(default=None),
    query: str | None = Query(default=None, max_length=200),
    minutes: int = Query(default=10080, ge=1, le=43200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
) -> LogListResponse:
    rows, total = await list_logs_paginated(
        ctx,
        db,
        service=service,
        level=level,
        query=query,
        minutes=minutes,
        limit=limit,
        offset=offset,
    )
    return LogListResponse(
        items=[_to_log_response(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/projects/{project_id}/logs/{log_id}", response_model=LogRecordResponse)
async def get_project_log(
    log_id: uuid.UUID,
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
) -> LogRecordResponse:
    entry = await get_log_by_id(ctx, db, log_id)
    return _to_log_response(entry)
