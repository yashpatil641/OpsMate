import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_project_member
from app.auth.permissions import ProjectContext
from app.core.security import generate_scoped_token
from app.db.base import utcnow
from app.db.models import IngestionApiKey, McpAccessToken
from app.db.session import get_db
from app.schemas.credentials import (
    DEFAULT_MCP_SCOPES,
    IngestionKeyCreate,
    IngestionKeyCreatedResponse,
    IngestionKeyResponse,
    McpTokenCreate,
    McpTokenCreatedResponse,
    McpTokenResponse,
)

router = APIRouter(prefix="/projects/{project_id}", tags=["credentials"])

ALLOWED_MCP_SCOPES = set(DEFAULT_MCP_SCOPES)


@router.get("/ingestion-keys", response_model=list[IngestionKeyResponse])
async def list_ingestion_keys(
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
) -> list[IngestionKeyResponse]:
    rows = (
        await db.execute(
            select(IngestionApiKey)
            .where(IngestionApiKey.project_id == ctx.project_id)
            .order_by(desc(IngestionApiKey.created_at))
        )
    ).scalars().all()
    return [
        IngestionKeyResponse(
            id=k.id,
            project_id=k.project_id,
            name=k.name,
            key_prefix=k.key_prefix,
            last_used_at=k.last_used_at,
            revoked_at=k.revoked_at,
            created_at=k.created_at,
        )
        for k in rows
    ]


@router.post(
    "/ingestion-keys",
    response_model=IngestionKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_ingestion_key(
    payload: IngestionKeyCreate,
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
) -> IngestionKeyCreatedResponse:
    raw_key, prefix, key_hash = generate_scoped_token("ing")
    key = IngestionApiKey(
        project_id=ctx.project_id,
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        created_by_user_id=ctx.user_id,
    )
    db.add(key)
    await db.commit()
    await db.refresh(key)
    return IngestionKeyCreatedResponse(
        id=key.id,
        project_id=key.project_id,
        name=key.name,
        key_prefix=key.key_prefix,
        last_used_at=key.last_used_at,
        revoked_at=key.revoked_at,
        created_at=key.created_at,
        raw_key=raw_key,
    )


@router.delete("/ingestion-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_ingestion_key(
    key_id: uuid.UUID,
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
) -> None:
    key = (
        await db.execute(
            select(IngestionApiKey).where(
                IngestionApiKey.id == key_id,
                IngestionApiKey.project_id == ctx.project_id,
            )
        )
    ).scalar_one_or_none()
    if not key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion API key not found."
        )
    if key.revoked_at is None:
        key.revoked_at = utcnow()
        await db.commit()


@router.get("/mcp-tokens", response_model=list[McpTokenResponse])
async def list_mcp_tokens(
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
) -> list[McpTokenResponse]:
    rows = (
        await db.execute(
            select(McpAccessToken)
            .where(McpAccessToken.project_id == ctx.project_id)
            .order_by(desc(McpAccessToken.created_at))
        )
    ).scalars().all()
    return [
        McpTokenResponse(
            id=t.id,
            project_id=t.project_id,
            name=t.name,
            token_prefix=t.token_prefix,
            scopes=list(t.scopes or []),
            last_used_at=t.last_used_at,
            revoked_at=t.revoked_at,
            created_at=t.created_at,
        )
        for t in rows
    ]


@router.post(
    "/mcp-tokens",
    response_model=McpTokenCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_mcp_token(
    payload: McpTokenCreate,
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
) -> McpTokenCreatedResponse:
    scopes = [s for s in payload.scopes if s in ALLOWED_MCP_SCOPES]
    if not scopes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"At least one valid scope is required: {sorted(ALLOWED_MCP_SCOPES)}",
        )
    raw_token, prefix, token_hash = generate_scoped_token("mcp")
    tok = McpAccessToken(
        project_id=ctx.project_id,
        created_by_user_id=ctx.user_id,
        name=payload.name.strip(),
        token_prefix=prefix,
        token_hash=token_hash,
        scopes=scopes,
    )
    db.add(tok)
    await db.commit()
    await db.refresh(tok)
    return McpTokenCreatedResponse(
        id=tok.id,
        project_id=tok.project_id,
        name=tok.name,
        token_prefix=tok.token_prefix,
        scopes=list(tok.scopes or []),
        last_used_at=tok.last_used_at,
        revoked_at=tok.revoked_at,
        created_at=tok.created_at,
        raw_token=raw_token,
    )


@router.delete("/mcp-tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_mcp_token(
    token_id: uuid.UUID,
    ctx: ProjectContext = Depends(require_project_member("admin")),
    db: AsyncSession = Depends(get_db),
) -> None:
    tok = (
        await db.execute(
            select(McpAccessToken).where(
                McpAccessToken.id == token_id,
                McpAccessToken.project_id == ctx.project_id,
            )
        )
    ).scalar_one_or_none()
    if not tok:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="MCP access token not found."
        )
    if tok.revoked_at is None:
        tok.revoked_at = utcnow()
        await db.commit()
