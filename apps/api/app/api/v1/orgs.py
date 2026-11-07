import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_user,
    require_org_membership,
    resolve_project_context,
)
from app.db.models import Organization, OrganizationMembership, Project, User
from app.db.session import get_db
from app.schemas.org import (
    OrganizationCreate,
    OrganizationResponse,
    ProjectCreate,
    ProjectResponse,
)
from app.services.services_svc import slugify

router = APIRouter(tags=["organizations-projects"])


@router.post(
    "/organizations",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization(
    payload: OrganizationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    slug = payload.slug or slugify(payload.name)
    existing = (
        await db.execute(select(Organization).where(Organization.slug == slug))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Organization slug '{slug}' is already taken.",
        )

    org = Organization(name=payload.name.strip(), slug=slug)
    db.add(org)
    await db.flush()

    membership = OrganizationMembership(
        organization_id=org.id,
        user_id=current_user.id,
        role="owner",
    )
    db.add(membership)
    await db.commit()
    await db.refresh(org)

    return OrganizationResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        role="owner",
        created_at=org.created_at,
    )


@router.get("/organizations", response_model=list[OrganizationResponse])
async def list_organizations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OrganizationResponse]:
    stmt = (
        select(Organization, OrganizationMembership.role)
        .join(OrganizationMembership, OrganizationMembership.organization_id == Organization.id)
        .where(OrganizationMembership.user_id == current_user.id)
        .order_by(Organization.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        OrganizationResponse(
            id=org.id,
            name=org.name,
            slug=org.slug,
            role=role,
            created_at=org.created_at,
        )
        for org, role in rows
    ]


@router.get("/organizations/{organization_id}", response_model=OrganizationResponse)
async def get_organization(
    organization_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    org, membership = await require_org_membership(organization_id, current_user, db)
    return OrganizationResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        role=membership.role,
        created_at=org.created_at,
    )


@router.post(
    "/organizations/{organization_id}/projects",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_project(
    organization_id: uuid.UUID,
    payload: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    org, membership = await require_org_membership(
        organization_id, current_user, db, min_role="admin"
    )
    slug = payload.slug or slugify(payload.name)
    existing = (
        await db.execute(
            select(Project).where(
                Project.organization_id == org.id,
                Project.slug == slug,
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Project slug '{slug}' already exists in this organization.",
        )

    proj = Project(
        organization_id=org.id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip() if payload.description else None,
    )
    db.add(proj)
    await db.commit()
    await db.refresh(proj)

    return ProjectResponse(
        id=proj.id,
        organization_id=proj.organization_id,
        organization_name=org.name,
        name=proj.name,
        slug=proj.slug,
        description=proj.description,
        role=membership.role,
        created_at=proj.created_at,
    )


@router.get("/projects", response_model=list[ProjectResponse])
async def list_projects(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectResponse]:
    stmt = (
        select(Project, Organization.name, OrganizationMembership.role)
        .join(Organization, Organization.id == Project.organization_id)
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Project.organization_id,
        )
        .where(OrganizationMembership.user_id == current_user.id)
        .order_by(Project.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        ProjectResponse(
            id=proj.id,
            organization_id=proj.organization_id,
            organization_name=org_name,
            name=proj.name,
            slug=proj.slug,
            description=proj.description,
            role=role,
            created_at=proj.created_at,
        )
        for proj, org_name, role in rows
    ]


@router.get("/projects/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    ctx = await resolve_project_context(project_id, current_user, db, min_role="member")
    proj = await db.get(Project, ctx.project_id)
    org = await db.get(Organization, ctx.organization_id)
    if not proj or not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return ProjectResponse(
        id=proj.id,
        organization_id=proj.organization_id,
        organization_name=org.name,
        name=proj.name,
        slug=proj.slug,
        description=proj.description,
        role=ctx.role,
        created_at=proj.created_at,
    )
