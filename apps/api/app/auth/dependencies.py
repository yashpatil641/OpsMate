import uuid
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.permissions import ProjectContext, has_min_role
from app.core.config import Settings, get_settings
from app.core.security import hash_token, verify_session_token
from app.db.base import utcnow
from app.db.models import IngestionApiKey, Organization, OrganizationMembership, Project, User
from app.db.session import get_db


def _verify_csrf_origin(request: Request, settings: Settings) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    candidate = origin
    if not candidate and referer:
        parsed = urlparse(referer)
        if parsed.scheme and parsed.netloc:
            candidate = f"{parsed.scheme}://{parsed.netloc}"
    if not candidate:
        return
    allowed = set(settings.cors_origins_list)
    request_origin = f"{request.url.scheme}://{request.url.netloc}"
    allowed.add(request_origin)
    if candidate.rstrip("/") not in {o.rstrip("/") for o in allowed}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Origin not allowed for cookie-authenticated request.",
        )


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    _verify_csrf_origin(request, settings)
    raw_uid = verify_session_token(token, settings)
    if not raw_uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )
    try:
        user_id = uuid.UUID(raw_uid)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session user.",
        ) from exc

    user = await db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or missing.",
        )
    return user


async def require_org_membership(
    organization_id: uuid.UUID,
    user: User,
    db: AsyncSession,
    min_role: str = "member",
) -> tuple[Organization, OrganizationMembership]:
    stmt = (
        select(Organization, OrganizationMembership)
        .join(OrganizationMembership, OrganizationMembership.organization_id == Organization.id)
        .where(
            Organization.id == organization_id,
            OrganizationMembership.user_id == user.id,
        )
    )
    row = (await db.execute(stmt)).first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this organization.",
        )
    org, membership = row
    if not has_min_role(membership.role, min_role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires organization role '{min_role}' or higher.",
        )
    return org, membership


async def resolve_project_context(
    project_id: uuid.UUID,
    user: User,
    db: AsyncSession,
    min_role: str = "member",
) -> ProjectContext:
    stmt = (
        select(Project, OrganizationMembership)
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Project.organization_id,
        )
        .where(
            Project.id == project_id,
            OrganizationMembership.user_id == user.id,
        )
    )
    row = (await db.execute(stmt)).first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Project not found or access denied.",
        )
    project, membership = row
    if not has_min_role(membership.role, min_role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires '{min_role}' role or higher for this action.",
        )
    return ProjectContext(
        organization_id=project.organization_id,
        project_id=project.id,
        project_slug=project.slug,
        project_name=project.name,
        auth_source="session",
        user_id=user.id,
        role=membership.role,
    )


def require_project_member(min_role: str = "member"):
    async def _dep(
        project_id: uuid.UUID,
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> ProjectContext:
        return await resolve_project_context(project_id, user, db, min_role=min_role)

    return _dep


async def resolve_ingestion_key_context(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> ProjectContext:
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer ingestion API key.",
        )
    raw_token = auth_header[7:].strip()
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty ingestion API key.",
        )

    token_hash = hash_token(raw_token)
    stmt = (
        select(IngestionApiKey, Project)
        .join(Project, Project.id == IngestionApiKey.project_id)
        .where(
            IngestionApiKey.key_hash == token_hash,
            IngestionApiKey.revoked_at.is_(None),
        )
    )
    row = (await db.execute(stmt)).first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked ingestion API key.",
        )
    api_key, project = row
    api_key.last_used_at = utcnow()
    await db.commit()

    return ProjectContext(
        organization_id=project.organization_id,
        project_id=project.id,
        project_slug=project.slug,
        project_name=project.name,
        auth_source="ingestion_key",
        scopes=["logs:write"],
        token_id=api_key.id,
    )
