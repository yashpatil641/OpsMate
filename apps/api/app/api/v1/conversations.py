import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import asc, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runner import run_investigation_turn
from app.auth.dependencies import require_project_member
from app.auth.permissions import ProjectContext
from app.core.config import Settings, get_settings
from app.db.models import Conversation, Message, ToolExecution
from app.db.session import get_db
from app.schemas.investigation import (
    ConversationCreate,
    ConversationDetailResponse,
    ConversationResponse,
    MessageCreate,
    MessageResponse,
    SendMessageResponse,
    ToolExecutionSummary,
)

router = APIRouter(prefix="/projects/{project_id}/conversations", tags=["investigations"])


@router.get("", response_model=list[ConversationResponse])
async def list_conversations(
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationResponse]:
    rows = (
        await db.execute(
            select(Conversation)
            .where(Conversation.project_id == ctx.project_id)
            .order_by(desc(Conversation.updated_at))
            .limit(50)
        )
    ).scalars().all()
    return [
        ConversationResponse(
            id=c.id,
            project_id=c.project_id,
            user_id=c.user_id,
            title=c.title,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in rows
    ]


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate,
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
) -> ConversationResponse:
    assert ctx.user_id is not None
    conv = Conversation(
        project_id=ctx.project_id,
        user_id=ctx.user_id,
        title=(payload.title or "New investigation").strip()[:200],
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return ConversationResponse(
        id=conv.id,
        project_id=conv.project_id,
        user_id=conv.user_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: uuid.UUID,
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.project_id == ctx.project_id,
            )
        )
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found."
        )

    msgs = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(asc(Message.created_at))
        )
    ).scalars().all()

    execs = (
        await db.execute(
            select(ToolExecution)
            .where(
                ToolExecution.conversation_id == conv.id,
                ToolExecution.project_id == ctx.project_id,
            )
            .order_by(asc(ToolExecution.created_at))
        )
    ).scalars().all()

    return ConversationDetailResponse(
        id=conv.id,
        project_id=conv.project_id,
        user_id=conv.user_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[
            MessageResponse(
                id=m.id,
                conversation_id=m.conversation_id,
                role=m.role,
                content=m.content,
                metadata=m.message_metadata or {},
                created_at=m.created_at,
            )
            for m in msgs
        ],
        tool_executions=[
            ToolExecutionSummary(
                id=te.id,
                tool_name=te.tool_name,
                purpose=te.purpose,
                input_summary=te.input_summary or {},
                status=te.status,
                result_summary=te.result_summary or {},
                duration_ms=te.duration_ms,
                created_at=te.created_at,
            )
            for te in execs
        ],
    )


@router.post("/{conversation_id}/messages", response_model=SendMessageResponse)
async def send_message(
    conversation_id: uuid.UUID,
    payload: MessageCreate,
    ctx: ProjectContext = Depends(require_project_member("member")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SendMessageResponse:
    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.project_id == ctx.project_id,
            )
        )
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found."
        )

    return await run_investigation_turn(
        ctx=ctx,
        db=db,
        conversation=conv,
        user_content=payload.content,
        settings=settings,
    )
