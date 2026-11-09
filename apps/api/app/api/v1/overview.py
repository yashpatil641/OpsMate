from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_project_member
from app.auth.permissions import ProjectContext
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.overview import ProjectOverviewResponse
from app.services.overview_svc import get_project_overview_service

router = APIRouter(prefix="/projects/{project_id}", tags=["overview"])


@router.get("/overview", response_model=ProjectOverviewResponse)
async def get_project_overview(
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProjectOverviewResponse:
    return await get_project_overview_service(ctx, db, settings)
