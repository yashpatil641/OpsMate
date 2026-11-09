import asyncio
import ipaddress
import json
import re
import socket
import time
import uuid
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.permissions import ProjectContext
from app.core.config import Settings
from app.core.security import redact_secrets
from app.db.base import utcnow
from app.db.models import Service
from app.schemas.service import HealthCheckResult, ServiceCreate, ServiceUpdate


class UnsafeUrlError(ValueError):
    """Raised when a health-check URL violates SSRF safety rules."""


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "service"


def _is_disallowed_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    if str(ip) == "169.254.169.254":
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    )


async def validate_health_url(url: str, settings: Settings) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in ("http", "https"):
        raise UnsafeUrlError("Health-check URL must use http or https.")
    if not parsed.hostname:
        raise UnsafeUrlError("Health-check URL must include a valid hostname.")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("Health-check URL must not contain embedded credentials.")

    hostname = parsed.hostname.lower()
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    host_port = f"{hostname}:{port}"

    allowlist = settings.allowed_private_health_hosts
    if hostname in allowlist or host_port in allowlist:
        return url.strip()

    # Reject literal private/loopback/metadata IPs immediately
    try:
        ipaddress.ip_address(hostname)
        if _is_disallowed_ip(hostname):
            raise UnsafeUrlError(
                f"Destination IP '{hostname}' is blocked by SSRF policy. "
                "Configure HEALTH_CHECK_ALLOW_PRIVATE_HOSTS explicitly for self-hosted internal endpoints."
            )
        return url.strip()
    except ValueError:
        pass

    # Resolve DNS and check every resolved IP address
    try:
        addr_info = await asyncio.to_thread(
            socket.getaddrinfo, hostname, port, type=socket.SOCK_STREAM
        )
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"Could not resolve hostname '{hostname}'.") from exc

    resolved_ips = {item[4][0] for item in addr_info if item[4]}
    if not resolved_ips:
        raise UnsafeUrlError(f"Hostname '{hostname}' resolved to no addresses.")

    for ip_str in resolved_ips:
        if _is_disallowed_ip(ip_str):
            raise UnsafeUrlError(
                f"Resolved address '{ip_str}' for '{hostname}' is blocked by SSRF policy."
            )

    return url.strip()


async def list_services_service(ctx: ProjectContext, db: AsyncSession) -> list[Service]:
    stmt = (
        select(Service)
        .where(Service.project_id == ctx.project_id)
        .order_by(Service.name.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_project_service(
    ctx: ProjectContext, db: AsyncSession, service_identifier: str
) -> Service | None:
    ident = service_identifier.strip().lower()
    stmt = select(Service).where(
        Service.project_id == ctx.project_id,
        (Service.slug == ident) | (Service.name.ilike(ident)),
    )
    return (await db.execute(stmt)).scalars().first()


async def create_service_service(
    ctx: ProjectContext,
    db: AsyncSession,
    payload: ServiceCreate,
    settings: Settings,
) -> Service:
    slug = payload.slug or slugify(payload.name)
    existing = (
        await db.execute(
            select(Service).where(Service.project_id == ctx.project_id, Service.slug == slug)
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Service with slug '{slug}' already exists in this project.",
        )

    validated_url: str | None = None
    if payload.health_check_url:
        try:
            validated_url = await validate_health_url(payload.health_check_url, settings)
        except UnsafeUrlError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc

    svc = Service(
        project_id=ctx.project_id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip() if payload.description else None,
        health_check_url=validated_url,
        health_check_enabled=payload.health_check_enabled,
        last_health_status="unknown",
    )
    db.add(svc)
    await db.commit()
    await db.refresh(svc)
    return svc


async def update_service_service(
    ctx: ProjectContext,
    db: AsyncSession,
    service_id: uuid.UUID,
    payload: ServiceUpdate,
    settings: Settings,
) -> Service:
    svc = (
        await db.execute(
            select(Service).where(Service.id == service_id, Service.project_id == ctx.project_id)
        )
    ).scalar_one_or_none()
    if not svc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found.")

    if payload.name is not None:
        svc.name = payload.name.strip()
    if payload.description is not None:
        svc.description = payload.description.strip() or None
    if payload.health_check_enabled is not None:
        svc.health_check_enabled = payload.health_check_enabled
    if payload.health_check_url is not None:
        if payload.health_check_url.strip() == "":
            svc.health_check_url = None
        else:
            try:
                svc.health_check_url = await validate_health_url(
                    payload.health_check_url, settings
                )
            except UnsafeUrlError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
                ) from exc

    svc.updated_at = utcnow()
    await db.commit()
    await db.refresh(svc)
    return svc


async def delete_service_service(
    ctx: ProjectContext,
    db: AsyncSession,
    service_id: uuid.UUID,
) -> None:
    svc = (
        await db.execute(
            select(Service).where(Service.id == service_id, Service.project_id == ctx.project_id)
        )
    ).scalar_one_or_none()
    if not svc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found.")
    await db.delete(svc)
    await db.commit()


def _summarize_health_response(status_code: int, raw_body: bytes) -> tuple[str, str]:
    text = raw_body.decode("utf-8", errors="replace").strip()
    cleaned_text, _ = redact_secrets(text[:280])

    parsed_status: str | None = None
    detail_note = ""
    if text.startswith("{"):
        try:
            payload = json.loads(text)
            if isinstance(payload, dict):
                raw_st = str(payload.get("status", "")).lower().strip()
                if raw_st in ("healthy", "ok", "up"):
                    parsed_status = "healthy"
                elif raw_st in ("degraded", "warning", "warn"):
                    parsed_status = "degraded"
                elif raw_st in ("unhealthy", "error", "down", "fail", "failing"):
                    parsed_status = "unhealthy"
                if payload.get("detail"):
                    detail_note = f" - {str(payload['detail'])[:160]}"
                elif payload.get("message"):
                    detail_note = f" - {str(payload['message'])[:160]}"
        except json.JSONDecodeError:
            pass

    if 200 <= status_code < 300:
        mapped = parsed_status or "healthy"
        summary = f"HTTP {status_code}{detail_note}"
    elif 500 <= status_code < 600:
        mapped = "unhealthy"
        summary = f"HTTP {status_code}{detail_note}"
    else:
        mapped = "degraded"
        summary = f"HTTP {status_code}{detail_note}"

    if not detail_note and cleaned_text and not cleaned_text.startswith("{"):
        summary = f"{summary}: {cleaned_text[:120]}"
    safe_summary, _ = redact_secrets(summary[:500])
    return mapped, safe_summary


async def check_service_health_service(
    ctx: ProjectContext,
    db: AsyncSession,
    *,
    service_identifier: str,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> HealthCheckResult:
    """Safely check a registered service's health endpoint (no arbitrary URLs)."""
    svc = await get_project_service(ctx, db, service_identifier)
    if not svc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Service '{service_identifier}' is not registered in this project.",
        )

    checked_at = utcnow()
    if not svc.health_check_url:
        svc.last_health_status = "unknown"
        svc.last_health_checked_at = checked_at
        svc.last_health_latency_ms = None
        svc.last_health_summary = "No health-check URL configured."
        await db.commit()
        return HealthCheckResult(
            service_id=svc.id,
            service_slug=svc.slug,
            service_name=svc.name,
            status="unknown",
            latency_ms=None,
            summary="No health-check URL configured for this service.",
            checked_at=checked_at,
        )

    if not svc.health_check_enabled:
        return HealthCheckResult(
            service_id=svc.id,
            service_slug=svc.slug,
            service_name=svc.name,
            status=svc.last_health_status,
            latency_ms=svc.last_health_latency_ms,
            summary="Health checks are disabled for this service.",
            checked_at=svc.last_health_checked_at or checked_at,
        )

    try:
        current_url = await validate_health_url(svc.health_check_url, settings)
    except UnsafeUrlError as exc:
        svc.last_health_status = "unknown"
        svc.last_health_checked_at = checked_at
        svc.last_health_latency_ms = None
        svc.last_health_summary = f"Blocked by SSRF policy: {exc}"[:500]
        await db.commit()
        return HealthCheckResult(
            service_id=svc.id,
            service_slug=svc.slug,
            service_name=svc.name,
            status="unknown",
            latency_ms=None,
            summary=svc.last_health_summary,
            checked_at=checked_at,
        )

    start = time.monotonic()
    mapped_status = "unhealthy"
    summary = "Health check failed."
    latency_ms: int | None = None

    own_client = http_client is None
    client = http_client or httpx.AsyncClient(
        timeout=settings.health_check_timeout_seconds,
        follow_redirects=False,
    )
    try:
        redirects_left = settings.health_check_max_redirects
        while True:
            async with client.stream("GET", current_url) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    if redirects_left <= 0:
                        mapped_status = "degraded"
                        summary = "Exceeded maximum redirect limit."
                        break
                    location = resp.headers.get("location")
                    if not location:
                        mapped_status = "degraded"
                        summary = f"HTTP {resp.status_code} redirect missing Location header."
                        break
                    next_url = urljoin(current_url, location)
                    current_url = await validate_health_url(next_url, settings)
                    redirects_left -= 1
                    continue

                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes():
                    total += len(chunk)
                    if total > settings.health_check_max_bytes:
                        chunks.append(chunk[: max(0, settings.health_check_max_bytes - (total - len(chunk)))])
                        break
                    chunks.append(chunk)
                raw_body = b"".join(chunks)
                latency_ms = int((time.monotonic() - start) * 1000)
                mapped_status, summary = _summarize_health_response(resp.status_code, raw_body)
                break
    except UnsafeUrlError as exc:
        mapped_status = "unknown"
        summary = f"Redirect blocked by SSRF policy: {exc}"[:500]
    except httpx.TimeoutException:
        latency_ms = int((time.monotonic() - start) * 1000)
        mapped_status = "unhealthy"
        summary = f"Health check timed out after {settings.health_check_timeout_seconds}s."
    except httpx.RequestError as exc:
        latency_ms = int((time.monotonic() - start) * 1000)
        mapped_status = "unhealthy"
        summary = f"Connection error: {type(exc).__name__}"
    finally:
        if own_client:
            await client.aclose()

    svc.last_health_status = mapped_status
    svc.last_health_checked_at = checked_at
    svc.last_health_latency_ms = latency_ms
    svc.last_health_summary = summary
    svc.updated_at = checked_at
    await db.commit()

    return HealthCheckResult(
        service_id=svc.id,
        service_slug=svc.slug,
        service_name=svc.name,
        status=mapped_status,
        latency_ms=latency_ms,
        summary=summary,
        checked_at=checked_at,
    )
