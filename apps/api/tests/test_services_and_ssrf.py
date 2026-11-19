import httpx
import pytest

from app.auth.permissions import ProjectContext
from app.core.config import Settings
from app.services.services_svc import (
    UnsafeUrlError,
    check_service_health_service,
    validate_health_url,
)
from tests.conftest import register_and_login


async def test_ssrf_url_validation_blocks_private_and_metadata(test_settings: Settings) -> None:
    blocked_urls = [
        "file:///etc/passwd",
        "ftp://example.com/health",
        "http://127.0.0.1:8000/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/health",
        "http://192.168.1.50/health",
        "http://[::1]:8080/health",
        "https://user:pass@example.com/health",
    ]
    for bad in blocked_urls:
        with pytest.raises(UnsafeUrlError):
            await validate_health_url(bad, test_settings)

    # Explicitly allowlisted demo host passes
    allowed = await validate_health_url("http://demo-service:8080/health/payment", test_settings)
    assert allowed == "http://demo-service:8080/health/payment"


async def test_service_crud_url_masking_and_health_check(
    client,
    db_session_factory,
    test_settings: Settings,
) -> None:
    await register_and_login(client, email="ops@acme.dev", name="Ops")
    org = (await client.post("/api/v1/organizations", json={"name": "Acme"})).json()
    proj = (
        await client.post(
            f"/api/v1/organizations/{org['id']}/projects",
            json={"name": "Core"},
        )
    ).json()

    # Rejects SSRF endpoint on registration
    bad_resp = await client.post(
        f"/api/v1/projects/{proj['id']}/services",
        json={
            "name": "evil",
            "health_check_url": "http://169.254.169.254/latest/meta-data/",
        },
    )
    assert bad_resp.status_code == 400

    # Masks sensitive query params in response
    create_resp = await client.post(
        f"/api/v1/projects/{proj['id']}/services",
        json={
            "name": "payment",
            "health_check_url": "http://demo-service:8080/health/payment?token=supersecret123",
        },
    )
    assert create_resp.status_code == 201
    svc = create_resp.json()
    assert "supersecret123" not in svc["health_check_url"]
    assert "REDACTED" in svc["health_check_url"]
    assert svc["last_health_status"] == "unknown"

    # Simulated HTTP transport for deterministic health check + redirect SSRF blocking
    def handler(request: httpx.Request) -> httpx.Response:
        if "redirect-evil" in str(request.url):
            return httpx.Response(
                302, headers={"Location": "http://169.254.169.254/latest/meta-data/"}
            )
        return httpx.Response(
            200,
            json={"status": "degraded", "detail": "DB pool at 20/20"},
        )

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    async with db_session_factory() as db:
        import uuid

        ctx = ProjectContext(
            organization_id=uuid.UUID(org["id"]),
            project_id=uuid.UUID(proj["id"]),
            project_slug=proj["slug"],
            project_name=proj["name"],
            auth_source="session",
        )
        res = await check_service_health_service(
            ctx,
            db,
            service_identifier="payment",
            settings=test_settings,
            http_client=mock_http,
        )
        assert res.status == "degraded"
        assert "DB pool at 20/20" in res.summary
    await mock_http.aclose()
