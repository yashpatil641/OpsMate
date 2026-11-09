import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_project_member
from app.auth.permissions import ProjectContext
from app.core.config import Settings, get_settings
from app.db.models import Service
from app.db.session import get_db
from app.schemas.service import (
    HealthCheckResult,
    ServiceCreate,
    ServiceResponse,
    ServiceUpdate,
    mask_sensitive_url,
)
from app.services.services_svc import (
    check_service_health_service,
    create_service_service,
    delete_service_service,
    list_services_service,
    update_service_service,
)

router = APIRouter(prefix="/projects/{project_id}/services", tags=["services"])


def _to_service_response(svc: Service) -> ServiceResponse:
    return ServiceResponse(
        id=svc.id,
        project_id=svc.project_id,
        name=svc.name,
        slug=svc.slug,
        description=svc.description,
        health_check_url=mask_sensitive_url(svc.health_check_url),
        health_check_enabled=svc.health_check_enabled,
        last_health_status=svc.last_health_status,
        last_health_checked_at=svc.last_health_checked_at,
        last_health_latency_ms=svc.last_health_latency_ms,
        last_health_summary=svc.last_health_summary,
        created_at=svc.created_at,
        updated_at=svc.updated_at,
    )


@router.get("", response_model=list[ServiceResponse])
async def list_services(
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
) -> list[ServiceResponse]:
    services = await list_services_service(ctx, db)
    return [_to_service_response(s) for s in services]


@router.post("", response_model=ServiceResponse, status_code=status.HTTP_201_CREATED)
async def create_service(
    payload: ServiceCreate,
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ServiceResponse:
    svc = await create_service_service(ctx, db, payload, settings)
    return _to_service_response(svc)


@router.patch("/{service_id}", response_model=ServiceResponse)
async def update_service(
    service_id: uuid.UUID,
    payload: ServiceUpdate,
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ServiceResponse:
    svc = await update_service_service(ctx, db, service_id, payload, settings)
    return _to_service_response(svc)


@router.delete("/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_service(
    service_id: uuid.UUID,
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await delete_service_service(ctx, db, service_id)


@router.post("/{service_id}/health-check", response_model=HealthCheckResult)
async def trigger_health_check(
    service_id: uuid.UUID,
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthCheckResult:
    svc = (
        await db.execute(
            select(Service).where(Service.id == service_id, Service.project_id == ctx.project_id)
        )
    ).scalar_one_or_none()
    if not svc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found.")
    return await check_service_health_service(
        ctx, db, service_identifier=svc.slug, settings=settings
    )
