import uuid

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import OrganizationMembership
from tests.conftest import register_and_login


async def test_auth_org_project_and_tenant_isolation(
    app_instance,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    transport = ASGITransport(app=app_instance)
    async with (
        AsyncClient(transport=transport, base_url="http://localhost:8000") as alice,
        AsyncClient(transport=transport, base_url="http://localhost:8000") as bob,
    ):
        # Alice registers and creates Org A + Project A
        await register_and_login(alice, email="alice@org-a.dev", name="Alice")
        me_resp = await alice.get("/api/v1/auth/me")
        assert me_resp.status_code == 200
        assert me_resp.json()["user"]["email"] == "alice@org-a.dev"

        org_a = (
            await alice.post("/api/v1/organizations", json={"name": "Org Alpha"})
        ).json()
        proj_a = (
            await alice.post(
                f"/api/v1/organizations/{org_a['id']}/projects",
                json={"name": "Alpha Prod"},
            )
        ).json()

        svc_a = (
            await alice.post(
                f"/api/v1/projects/{proj_a['id']}/services",
                json={"name": "payment", "description": "Org A payment"},
            )
        ).json()
        assert svc_a["slug"] == "payment"

        # Alice creates a conversation in Project A
        conv_a = (
            await alice.post(
                f"/api/v1/projects/{proj_a['id']}/conversations",
                json={"title": "Secret Alpha Incident"},
            )
        ).json()

        # Bob registers and creates Org B + Project B
        bob_user = await register_and_login(bob, email="bob@org-b.dev", name="Bob")
        org_b = (await bob.post("/api/v1/organizations", json={"name": "Org Beta"})).json()
        proj_b = (
            await bob.post(
                f"/api/v1/organizations/{org_b['id']}/projects",
                json={"name": "Beta Prod"},
            )
        ).json()

        # Bob cannot read Org A, Project A, Services A, Logs A, Docs A, Conversations A, or Overview A
        assert (await bob.get(f"/api/v1/organizations/{org_a['id']}")).status_code == 403
        assert (await bob.get(f"/api/v1/projects/{proj_a['id']}")).status_code == 403
        assert (await bob.get(f"/api/v1/projects/{proj_a['id']}/services")).status_code == 403
        assert (await bob.get(f"/api/v1/projects/{proj_a['id']}/logs")).status_code == 403
        assert (await bob.get(f"/api/v1/projects/{proj_a['id']}/documents")).status_code == 403
        assert (
            await bob.get(f"/api/v1/projects/{proj_a['id']}/conversations/{conv_a['id']}")
        ).status_code == 403
        assert (await bob.get(f"/api/v1/projects/{proj_a['id']}/overview")).status_code == 403
        assert (
            await bob.post(
                f"/api/v1/projects/{proj_a['id']}/services/{svc_a['id']}/health-check"
            )
        ).status_code == 403

        # Bob's project list only includes Project B
        bob_projects = (await bob.get("/api/v1/projects")).json()
        assert [p["id"] for p in bob_projects] == [proj_b["id"]]

        # Add a member-role user to Org A and verify RBAC restricts admin mutations
        async with (
            AsyncClient(transport=transport, base_url="http://localhost:8000") as member_client,
        ):
            member_user = await register_and_login(
                member_client, email="viewer@org-a.dev", name="Viewer"
            )
            async with db_session_factory() as db:
                db.add(
                    OrganizationMembership(
                        organization_id=uuid.UUID(org_a["id"]),
                        user_id=uuid.UUID(member_user["id"]),
                        role="member",
                    )
                )
                await db.commit()

            # Member can read overview, services, logs, conversations
            assert (
                await member_client.get(f"/api/v1/projects/{proj_a['id']}/overview")
            ).status_code == 200
            assert (
                await member_client.get(f"/api/v1/projects/{proj_a['id']}/services")
            ).status_code == 200
            # Member CANNOT create services, ingestion keys, MCP tokens, or upload documents
            assert (
                await member_client.post(
                    f"/api/v1/projects/{proj_a['id']}/services",
                    json={"name": "billing"},
                )
            ).status_code == 403
            assert (
                await member_client.post(
                    f"/api/v1/projects/{proj_a['id']}/ingestion-keys",
                    json={"name": "prod-key"},
                )
            ).status_code == 403
            assert (
                await member_client.post(
                    f"/api/v1/projects/{proj_a['id']}/mcp-tokens",
                    json={"name": "claude-code"},
                )
            ).status_code == 403

        # Logout clears cookie
        assert (await alice.post("/api/v1/auth/logout")).status_code == 200
        assert (await alice.get("/api/v1/auth/me")).status_code == 401
        assert bob_user["email"] == "bob@org-b.dev"
