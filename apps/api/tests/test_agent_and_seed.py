import uuid
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.runner import run_investigation_turn
from app.auth.permissions import ProjectContext
from app.core.config import Settings
from app.db.models import Conversation
from app.providers.llm import LLMCompletionResult, LLMToolCall, LLMToolSpec
from app.seed_demo import seed_demo_data
from tests.conftest import DeterministicTestEmbeddingProvider, register_and_login


class ScriptedInvestigationLLM:
    """Deterministic LLM mock that invokes search_logs, check_service_health, and search_runbooks."""

    def __init__(self) -> None:
        self.step = 0

    async def complete(
        self, *, messages: list[dict[str, Any]], tools: list[LLMToolSpec]
    ) -> LLMCompletionResult:
        self.step += 1
        if self.step == 1:
            return LLMCompletionResult(
                tool_calls=[
                    LLMToolCall(
                        id="call_logs",
                        name="search_logs",
                        arguments={"service": "payment", "levels": ["ERROR"], "limit": 10},
                    ),
                    LLMToolCall(
                        id="call_health",
                        name="check_service_health",
                        arguments={"service": "payment"},
                    ),
                    LLMToolCall(
                        id="call_rag",
                        name="search_runbooks",
                        arguments={
                            "query": "connection pool exhaustion 500 errors",
                            "service": "payment",
                            "top_k": 3,
                        },
                    ),
                ]
            )
        # Inspect tool outputs returned by OpsMate so final answer reflects real seeded records
        return LLMCompletionResult(
            content=(
                "1. **Summary**: The `payment` service is returning intermittent HTTP 500 errors "
                "correlated with database connection-pool acquisition timeouts.\n\n"
                "2. **Evidence**: Logs show `Timeout acquiring database connection from pool` with "
                "`pool_in_use=20` out of `pool_size=20` (`trace_id: tr_9b77a2`, `tr_9b77a4`). "
                "Health check reports `degraded` (`DB pool saturation`). Runbook `payment-runbook.md` "
                "documents this exact signature.\n\n"
                "3. **Likely cause**: Database connection-pool exhaustion during checkout spikes.\n\n"
                "4. **Recommended next steps**: Inspect `pg_stat_activity` (read-only) and verify "
                "transactions do not hold connections open across external gateway calls.\n\n"
                "5. **Confidence / limitations**: High correlation in logs and health status; "
                "database server-side lock metrics are not directly connected yet."
            )
        )


async def test_missing_llm_key_returns_clear_503_not_fake_answer(client) -> None:
    await register_and_login(client, email="agent@acme.dev")
    org = (await client.post("/api/v1/organizations", json={"name": "AgentOrg"})).json()
    proj = (
        await client.post(
            f"/api/v1/organizations/{org['id']}/projects", json={"name": "AgentProj"}
        )
    ).json()
    conv = (
        await client.post(
            f"/api/v1/projects/{proj['id']}/conversations", json={"title": "Test"}
        )
    ).json()

    resp = await client.post(
        f"/api/v1/projects/{proj['id']}/conversations/{conv['id']}/messages",
        json={"content": "Why is payment failing?"},
    )
    assert resp.status_code == 503
    assert "LLM_API_KEY" in resp.json()["detail"]


async def test_seeded_demo_investigation_end_to_end(
    db_session_factory: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    embedder = DeterministicTestEmbeddingProvider()

    def demo_health_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/payment"):
            return httpx.Response(
                200,
                json={"status": "degraded", "detail": "DB pool saturation 20/20"},
            )
        return httpx.Response(200, json={"status": "healthy"})

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(demo_health_handler))
    async with db_session_factory() as db:
        seeded = await seed_demo_data(db, test_settings, embedding_provider=embedder)
        # Re-running seed_demo_data is idempotent
        seeded_again = await seed_demo_data(db, test_settings, embedding_provider=embedder)
        assert seeded["project_id"] == seeded_again["project_id"]

        proj_id = uuid.UUID(seeded["project_id"])
        org_id = uuid.UUID(seeded["organization_id"])
        from sqlalchemy import select

        from app.db.models import User

        user = (
            await db.execute(select(User).where(User.email == seeded["user_email"]))
        ).scalar_one()

        conv = Conversation(
            project_id=proj_id,
            user_id=user.id,
            title="New investigation",
        )
        db.add(conv)
        await db.commit()
        await db.refresh(conv)

        ctx = ProjectContext(
            organization_id=org_id,
            project_id=proj_id,
            project_slug=seeded["project_slug"],
            project_name="Acme Checkout Platform",
            auth_source="session",
            user_id=user.id,
            role="owner",
        )
        result = await run_investigation_turn(
            ctx=ctx,
            db=db,
            conversation=conv,
            user_content="Why is the payment service returning intermittent 500 errors?",
            settings=test_settings,
            llm_provider=ScriptedInvestigationLLM(),
            embedding_provider=embedder,
            http_client=mock_http,
        )

    await mock_http.aclose()

    tool_names = [te.tool_name for te in result.tool_executions]
    assert tool_names == ["search_logs", "check_service_health", "search_runbooks"]
    assert all(te.status == "success" for te in result.tool_executions)

    log_evidence = [e for e in result.evidence if e.type == "log"]
    doc_evidence = [e for e in result.evidence if e.type == "document_chunk"]
    health_evidence = [e for e in result.evidence if e.type == "health_check"]
    assert len(log_evidence) >= 2
    assert any("pool" in e.summary.lower() for e in log_evidence)
    assert len(doc_evidence) >= 1
    assert doc_evidence[0].document_name == "payment-runbook.md"
    assert len(health_evidence) == 1
    assert "degraded" in health_evidence[0].label
