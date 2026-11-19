from httpx import ASGITransport, AsyncClient

from tests.conftest import register_and_login


async def test_log_ingestion_key_redaction_and_revocation(client: AsyncClient) -> None:
    await register_and_login(client, email="logs@acme.dev", name="LogsAdmin")
    org = (await client.post("/api/v1/organizations", json={"name": "LogOrg"})).json()
    proj = (
        await client.post(
            f"/api/v1/organizations/{org['id']}/projects", json={"name": "Payments"}
        )
    ).json()
    await client.post(f"/api/v1/projects/{proj['id']}/services", json={"name": "payment"})

    key_resp = await client.post(
        f"/api/v1/projects/{proj['id']}/ingestion-keys",
        json={"name": "collector-key"},
    )
    assert key_resp.status_code == 201
    key_data = key_resp.json()
    raw_key = key_data["raw_key"]

    # Listing keys never returns raw_key
    list_resp = await client.get(f"/api/v1/projects/{proj['id']}/ingestion-keys")
    assert list_resp.status_code == 200
    assert "raw_key" not in list_resp.json()[0]

    # HTTP ingestion accepts valid + rejects unknown service, and redacts secrets
    ingest_resp = await client.post(
        "/api/v1/ingest/logs",
        headers={"Authorization": f"Bearer {raw_key}"},
        json={
            "events": [
                {
                    "service": "payment",
                    "level": "ERROR",
                    "message": "Timeout connecting with api_key=sk-1234567890abcdef12345",
                    "trace_id": "tr_100",
                    "attributes": {"password": "my-secret-password", "route": "/api/checkout"},
                },
                {
                    "service": "nonexistent",
                    "level": "INFO",
                    "message": "Should be rejected",
                },
            ]
        },
    )
    assert ingest_resp.status_code == 200
    body = ingest_resp.json()
    assert body["accepted"] == 1
    assert body["rejected"] == 1

    logs_resp = await client.get(f"/api/v1/projects/{proj['id']}/logs?query=Timeout")
    assert logs_resp.status_code == 200
    items = logs_resp.json()["items"]
    assert len(items) == 1
    assert "sk-1234567890abcdef12345" not in items[0]["message"]
    assert items[0]["attributes"]["password"] == "[REDACTED]"

    # Bulk JSON upload
    bulk_resp = await client.post(
        f"/api/v1/projects/{proj['id']}/logs/import",
        files={
            "file": (
                "logs.ndjson",
                b'{"service":"payment","level":"INFO","message":"Bulk event ok"}\n'
                b'{"service":"unknown","level":"INFO","message":"Bad service"}\n',
                "application/x-ndjson",
            )
        },
    )
    assert bulk_resp.status_code == 200
    assert bulk_resp.json()["accepted"] == 1
    assert bulk_resp.json()["rejected"] == 1

    # Revoking ingestion key takes effect immediately
    del_resp = await client.delete(
        f"/api/v1/projects/{proj['id']}/ingestion-keys/{key_data['id']}"
    )
    assert del_resp.status_code == 204
    revoked_ingest = await client.post(
        "/api/v1/ingest/logs",
        headers={"Authorization": f"Bearer {raw_key}"},
        json={"service": "payment", "level": "INFO", "message": "Should fail"},
    )
    assert revoked_ingest.status_code == 401


async def test_rag_document_upload_and_cross_project_isolation(
    app_instance, test_settings, db_session_factory
) -> None:
    transport = ASGITransport(app=app_instance)
    async with (
        AsyncClient(transport=transport, base_url="http://localhost:8000") as org1_client,
        AsyncClient(transport=transport, base_url="http://localhost:8000") as org2_client,
    ):
        await register_and_login(org1_client, email="doc1@org1.dev")
        org1 = (await org1_client.post("/api/v1/organizations", json={"name": "Org1"})).json()
        p1 = (
            await org1_client.post(
                f"/api/v1/organizations/{org1['id']}/projects", json={"name": "P1"}
            )
        ).json()

        await register_and_login(org2_client, email="doc2@org2.dev")
        org2 = (await org2_client.post("/api/v1/organizations", json={"name": "Org2"})).json()
        p2 = (
            await org2_client.post(
                f"/api/v1/organizations/{org2['id']}/projects", json={"name": "P2"}
            )
        ).json()

        # Upload secret-containing runbook to Org1 P1
        up1 = await org1_client.post(
            f"/api/v1/projects/{p1['id']}/documents",
            files={
                "file": (
                    "alpha-runbook.md",
                    b"# Alpha Payment Runbook\nConnection pool exhaustion fix.\n"
                    b"Never leak sk-secretkeyvalue1234567890.\n",
                    "text/markdown",
                )
            },
        )
        assert up1.status_code == 201
        assert up1.json()["status"] == "ready"
        assert up1.json()["chunk_count"] >= 1

        # Upload distinct runbook to Org2 P2
        up2 = await org2_client.post(
            f"/api/v1/projects/{p2['id']}/documents",
            files={
                "file": (
                    "beta-runbook.md",
                    b"# Beta Auth Runbook\nRedis cache eviction troubleshooting.\n",
                    "text/markdown",
                )
            },
        )
        assert up2.status_code == 201

        # Reject unsupported extension
        bad_up = await org1_client.post(
            f"/api/v1/projects/{p1['id']}/documents",
            files={"file": ("script.sh", b"#!/bin/bash\necho hi", "text/plain")},
        )
        assert bad_up.status_code == 400

        # Direct service-level RAG search in P2 must never see P1's chunks
        import uuid

        from app.auth.permissions import ProjectContext
        from app.services.documents_svc import search_runbooks_service

        ctx_p2 = ProjectContext(
            organization_id=uuid.UUID(org2["id"]),
            project_id=uuid.UUID(p2["id"]),
            project_slug=p2["slug"],
            project_name=p2["name"],
            auth_source="session",
        )
        ctx_p1 = ProjectContext(
            organization_id=uuid.UUID(org1["id"]),
            project_id=uuid.UUID(p1["id"]),
            project_slug=p1["slug"],
            project_name=p1["name"],
            auth_source="session",
        )
        async with db_session_factory() as db:
            p2_hits = await search_runbooks_service(
                ctx_p2, db, query="Alpha Payment connection pool exhaustion", settings=test_settings
            )
            assert all(h.document_name != "alpha-runbook.md" for h in p2_hits)

            p1_hits = await search_runbooks_service(
                ctx_p1, db, query="connection pool exhaustion", settings=test_settings
            )
            assert len(p1_hits) >= 1
            assert p1_hits[0].document_name == "alpha-runbook.md"
            assert "sk-secretkeyvalue1234567890" not in p1_hits[0].content
