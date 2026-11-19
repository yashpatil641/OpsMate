from httpx import ASGITransport, AsyncClient

from tests.conftest import register_and_login

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


async def _mcp_rpc(
    client: AsyncClient,
    *,
    method: str,
    params: dict | None = None,
    token: str | None = None,
    rpc_id: int = 1,
):
    headers = dict(MCP_HEADERS)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return await client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": rpc_id,
            "method": method,
            "params": params or {},
        },
    )


async def test_mcp_streamable_http_auth_tools_isolation_and_revocation(app_instance) -> None:
    transport = ASGITransport(app=app_instance)
    async with (
        app_instance.state.mcp_server.session_manager.run(),
        AsyncClient(transport=transport, base_url="http://localhost:8000") as alice,
        AsyncClient(transport=transport, base_url="http://localhost:8000") as bob,
        AsyncClient(transport=transport, base_url="http://localhost:8000") as mcp_client,
    ):
        # Org A setup
        await register_and_login(alice, email="mcp-a@acme.dev")
        org_a = (await alice.post("/api/v1/organizations", json={"name": "MCP Org A"})).json()
        proj_a = (
            await alice.post(
                f"/api/v1/organizations/{org_a['id']}/projects", json={"name": "Proj A"}
            )
        ).json()
        await alice.post(f"/api/v1/projects/{proj_a['id']}/services", json={"name": "payment"})
        await alice.post(
            f"/api/v1/projects/{proj_a['id']}/logs/import",
            json={
                "events": [
                    {
                        "service": "payment",
                        "level": "ERROR",
                        "message": "ORG_A_ONLY_PAYMENT_TIMEOUT",
                    }
                ]
            },
        )
        await alice.post(
            f"/api/v1/projects/{proj_a['id']}/documents",
            files={"file": ("org-a-guide.md", b"# Org A Runbook\nAlpha steps.", "text/markdown")},
        )
        tok_a = (
            await alice.post(
                f"/api/v1/projects/{proj_a['id']}/mcp-tokens",
                json={"name": "claude-a", "scopes": ["logs:read", "services:read", "runbooks:read"]},
            )
        ).json()
        raw_token_a = tok_a["raw_token"]

        # Org B setup with identically named service 'payment'
        await register_and_login(bob, email="mcp-b@acme.dev")
        org_b = (await bob.post("/api/v1/organizations", json={"name": "MCP Org B"})).json()
        proj_b = (
            await bob.post(
                f"/api/v1/organizations/{org_b['id']}/projects", json={"name": "Proj B"}
            )
        ).json()
        await bob.post(f"/api/v1/projects/{proj_b['id']}/services", json={"name": "payment"})
        await bob.post(
            f"/api/v1/projects/{proj_b['id']}/logs/import",
            json={
                "events": [
                    {
                        "service": "payment",
                        "level": "ERROR",
                        "message": "ORG_B_SECRET_PAYMENT_FAILURE",
                    }
                ]
            },
        )

        # 1. Missing or invalid token -> 401
        assert (await _mcp_rpc(mcp_client, method="tools/list")).status_code == 401
        assert (
            await _mcp_rpc(mcp_client, method="tools/list", token="invalid_token_xyz")
        ).status_code == 401

        # 2. Initialize & discover tools with Project A token
        init_resp = await _mcp_rpc(
            mcp_client,
            method="initialize",
            token=raw_token_a,
            params={
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest-mcp", "version": "1.0"},
            },
        )
        assert init_resp.status_code == 200, init_resp.text

        list_resp = await _mcp_rpc(mcp_client, method="tools/list", token=raw_token_a, rpc_id=2)
        assert list_resp.status_code == 200, list_resp.text
        tool_names = {t["name"] for t in list_resp.json()["result"]["tools"]}
        assert {"list_services", "search_logs", "check_service_health", "search_runbooks"} <= tool_names

        # 3. Call search_logs via MCP -> only returns Org A logs, never Org B
        call_resp = await _mcp_rpc(
            mcp_client,
            method="tools/call",
            token=raw_token_a,
            rpc_id=3,
            params={"name": "search_logs", "arguments": {"service": "payment", "limit": 10}},
        )
        assert call_resp.status_code == 200, call_resp.text
        text_dump = call_resp.text
        assert "ORG_A_ONLY_PAYMENT_TIMEOUT" in text_dump
        assert "ORG_B_SECRET_PAYMENT_FAILURE" not in text_dump

        # 4. Call search_runbooks via MCP -> returns Org A runbook
        rag_resp = await _mcp_rpc(
            mcp_client,
            method="tools/call",
            token=raw_token_a,
            rpc_id=4,
            params={"name": "search_runbooks", "arguments": {"query": "Alpha steps"}},
        )
        assert rag_resp.status_code == 200
        assert "org-a-guide.md" in rag_resp.text

        # 5. Calling tool without granted scope ('health:read') fails tool call cleanly
        health_resp = await _mcp_rpc(
            mcp_client,
            method="tools/call",
            token=raw_token_a,
            rpc_id=5,
            params={"name": "check_service_health", "arguments": {"service": "payment"}},
        )
        assert health_resp.status_code == 200
        assert health_resp.json()["result"]["isError"] is True

        # 6. Revoking MCP token takes effect immediately on next request
        del_tok = await alice.delete(
            f"/api/v1/projects/{proj_a['id']}/mcp-tokens/{tok_a['id']}"
        )
        assert del_tok.status_code == 204
        after_revoke = await _mcp_rpc(
            mcp_client, method="tools/list", token=raw_token_a, rpc_id=6
        )
        assert after_revoke.status_code == 401
