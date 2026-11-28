import json
import logging
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.prompts import build_investigation_system_prompt
from app.agent.tools import (
    execute_agent_tool,
    get_agent_tool_specs,
    serialize_tool_result_for_llm,
)
from app.auth.permissions import ProjectContext
from app.core.config import Settings
from app.db.base import utcnow
from app.db.models import Conversation, Message, ToolExecution
from app.providers.embeddings import EmbeddingProvider
from app.providers.llm import LLMConfigError, LLMProvider, get_llm_provider
from app.schemas.investigation import (
    EvidenceItem,
    MessageResponse,
    SendMessageResponse,
    ToolExecutionSummary,
)
from app.services.services_svc import list_services_service

logger = logging.getLogger(__name__)


async def run_investigation_turn(
    *,
    ctx: ProjectContext,
    db: AsyncSession,
    conversation: Conversation,
    user_content: str,
    settings: Settings,
    llm_provider: LLMProvider | None = None,
    embedding_provider: EmbeddingProvider | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> SendMessageResponse:
    """Execute one bounded user-turn investigation loop with real tool calls."""
    # Validate LLM configuration BEFORE mutating state so missing keys never fake AI answers
    try:
        llm = llm_provider or get_llm_provider(settings)
    except LLMConfigError as exc:
        logger.warning("LLM configuration error during investigation: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    # Load recent conversation history before adding the new message
    history_rows = list(
        (
            await db.execute(
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(desc(Message.created_at))
                .limit(8)
            )
        )
        .scalars()
        .all()
    )
    history_rows.reverse()

    user_msg = Message(
        conversation_id=conversation.id,
        role="user",
        content=user_content.strip(),
        message_metadata={},
    )
    db.add(user_msg)
    if conversation.title == "New investigation" and user_content.strip():
        conversation.title = user_content.strip()[:120]
    conversation.updated_at = utcnow()
    await db.commit()
    await db.refresh(user_msg)

    services = await list_services_service(ctx, db)
    system_prompt = build_investigation_system_prompt(
        project_name=ctx.project_name,
        project_slug=ctx.project_slug,
        services=services,
    )

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for hist in history_rows:
        messages.append({"role": hist.role, "content": hist.content})
    messages.append({"role": "user", "content": user_msg.content})

    tool_specs = get_agent_tool_specs()
    tool_executions: list[ToolExecution] = []
    evidence_items: list[EvidenceItem] = []
    seen_evidence_keys: set[tuple[str, str]] = set()
    tool_calls_used = 0
    final_answer: str | None = None

    for _iteration in range(settings.agent_max_iterations):
        allow_tools = tool_calls_used < settings.agent_max_tool_calls
        try:
            completion = await llm.complete(
                messages=messages,
                tools=tool_specs if allow_tools else [],
            )
        except Exception as exc:
            logger.exception("LLM provider call failed: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"LLM provider error: {type(exc).__name__}: {str(exc)[:200]}",
            ) from exc

        if not completion.tool_calls or not allow_tools:
            final_answer = (completion.content or "").strip()
            break

        assistant_tool_calls_payload = []
        for tc in completion.tool_calls:
            tc_payload: dict[str, Any] = {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
            }
            if tc.extra_content:
                tc_payload["extra_content"] = tc.extra_content
            assistant_tool_calls_payload.append(tc_payload)
        messages.append(
            {
                "role": "assistant",
                "content": completion.content or "",
                "tool_calls": assistant_tool_calls_payload,
            }
        )

        for tc in completion.tool_calls:
            if tool_calls_used >= settings.agent_max_tool_calls:
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(
                            {"error": "Tool call budget reached for this turn. Summarize available evidence."}
                        ),
                    }
                )
                continue

            tool_calls_used += 1
            payload, exec_rec, new_evidence = await execute_agent_tool(
                ctx=ctx,
                db=db,
                settings=settings,
                tool_name=tc.name,
                raw_arguments=tc.arguments,
                conversation_id=conversation.id,
                source="web_agent",
                embedding_provider=embedding_provider,
                http_client=http_client,
            )
            tool_executions.append(exec_rec)
            for item in new_evidence:
                key = (item.type, item.id)
                if key not in seen_evidence_keys:
                    seen_evidence_keys.add(key)
                    evidence_items.append(item)

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": serialize_tool_result_for_llm(payload),
                }
            )

    if not final_answer:
        # One final synthesis call without tools if loop hit iteration cap
        try:
            completion = await llm.complete(messages=messages, tools=[])
            final_answer = (completion.content or "").strip()
        except Exception:
            final_answer = ""

    if not final_answer:
        final_answer = (
            "**Summary**\nInvestigation reached the step limit before producing a full narrative.\n\n"
            "**Confidence / limitations**\nPlease review the tool execution timeline below or ask a "
            "narrower follow-up question."
        )

    evidence_dicts = [e.model_dump() for e in evidence_items[:40]]
    assistant_msg = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=final_answer,
        message_metadata={
            "evidence": evidence_dicts,
            "tool_execution_ids": [str(te.id) for te in tool_executions],
            "tool_calls_count": len(tool_executions),
        },
    )
    db.add(assistant_msg)
    conversation.updated_at = utcnow()
    await db.commit()
    await db.refresh(assistant_msg)

    return SendMessageResponse(
        user_message=MessageResponse(
            id=user_msg.id,
            conversation_id=user_msg.conversation_id,
            role=user_msg.role,
            content=user_msg.content,
            metadata=user_msg.message_metadata or {},
            created_at=user_msg.created_at,
        ),
        assistant_message=MessageResponse(
            id=assistant_msg.id,
            conversation_id=assistant_msg.conversation_id,
            role=assistant_msg.role,
            content=assistant_msg.content,
            metadata=assistant_msg.message_metadata or {},
            created_at=assistant_msg.created_at,
        ),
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
            for te in tool_executions
        ],
        evidence=evidence_items[:40],
    )
