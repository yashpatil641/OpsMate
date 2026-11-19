import asyncio
import logging
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.permissions import ProjectContext
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.db.base import utcnow
from app.db.models import (
    Document,
    LogEntry,
    Organization,
    OrganizationMembership,
    Project,
    Service,
    User,
)
from app.db.session import get_session_factory
from app.providers.embeddings import EmbeddingProvider
from app.services.documents_svc import upload_and_index_document_service

logger = logging.getLogger(__name__)

PAYMENT_RUNBOOK_MD = """# Payment Service Troubleshooting Runbook

## Overview
The `payment` service processes checkout authorizations, captures, and refunds against the primary
transactional PostgreSQL cluster using a bounded SQLAlchemy/PgBouncer connection pool (default
`pool_size=20`, `acquire_timeout_ms=5000`).

## Incident Pattern: Intermittent HTTP 500 Errors & Pool Exhaustion

### Symptoms
- Intermittent HTTP `500 Internal Server Error` responses on `/api/checkout` or `/api/refunds`.
- Structured error logs containing `Timeout acquiring database connection from pool` or `QueuePool limit reached`.
- Log attributes showing `pool_in_use` equal to `pool_size` (for example `20 / 20`) and request `duration_ms >= 5000`.
- Service `/health/payment` reporting `degraded` due to database pool saturation while `auth` and
  `notification` remain `healthy`.

### Common Contributing Factors
1. Long-running transactions or unclosed database sessions holding connections across external
   payment gateway HTTP calls.
2. Sudden burst of concurrent `/api/checkout` requests exceeding `pool_size`.
3. Missing statement timeouts causing slow queries to pin connections in the pool.

### Safe Diagnostic Next Steps (Read-Only)
1. Inspect recent `ERROR` logs on `payment` for `pool_in_use`, `pool_size`, `route`, and `trace_id`
   to confirm whether timeouts cluster on a specific endpoint.
2. Verify whether upstream dependencies (`auth`, database cluster metrics, payment gateway latency)
   show elevated response times around the same timestamps.
3. Review recent application deploys or connection-pool configuration changes
   (`SQLALCHEMY_POOL_SIZE`, `MAX_OVERFLOW`, gateway HTTP client timeouts inside DB transactions).
4. Inspect PostgreSQL `pg_stat_activity` (read-only) for `idle in transaction` sessions or lock
   contention before adjusting pool limits.
"""


async def seed_demo_data(
    db: AsyncSession,
    settings: Settings,
    *,
    embedding_provider: EmbeddingProvider | None = None,
) -> dict[str, str]:
    email = settings.seed_demo_email.strip().lower()
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if not user:
        user = User(
            email=email,
            password_hash=hash_password(settings.seed_demo_password),
            display_name=settings.seed_demo_name,
            is_active=True,
        )
        db.add(user)
        await db.flush()

    org_slug = "acme-demo"
    org = (
        await db.execute(select(Organization).where(Organization.slug == org_slug))
    ).scalar_one_or_none()
    if not org:
        org = Organization(name=settings.seed_demo_org_name, slug=org_slug)
        db.add(org)
        await db.flush()

    membership = (
        await db.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org.id,
                OrganizationMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not membership:
        db.add(
            OrganizationMembership(
                organization_id=org.id,
                user_id=user.id,
                role="owner",
            )
        )
        await db.flush()

    proj_slug = settings.seed_demo_project_slug
    proj = (
        await db.execute(
            select(Project).where(
                Project.organization_id == org.id,
                Project.slug == proj_slug,
            )
        )
    ).scalar_one_or_none()
    if not proj:
        proj = Project(
            organization_id=org.id,
            name="Acme Checkout Platform",
            slug=proj_slug,
            description="Demo production-like e-commerce services for incident investigation.",
        )
        db.add(proj)
        await db.flush()

    base_health = settings.seed_demo_service_host.rstrip("/")
    service_defs = [
        (
            "payment",
            "Payment Service",
            "Handles checkout charges, captures, and refunds.",
            f"{base_health}/health/payment",
        ),
        (
            "auth",
            "Auth Service",
            "Issues and validates user session tokens and OAuth assertions.",
            f"{base_health}/health/auth",
        ),
        (
            "notification",
            "Notification Service",
            "Dispatches order confirmation emails and webhooks.",
            f"{base_health}/health/notification",
        ),
    ]

    services_map: dict[str, Service] = {}
    for slug, name, desc, health_url in service_defs:
        svc = (
            await db.execute(
                select(Service).where(Service.project_id == proj.id, Service.slug == slug)
            )
        ).scalar_one_or_none()
        if not svc:
            svc = Service(
                project_id=proj.id,
                name=name,
                slug=slug,
                description=desc,
                health_check_url=health_url,
                health_check_enabled=True,
                last_health_status="unknown",
            )
            db.add(svc)
            await db.flush()
        services_map[slug] = svc

    await db.commit()

    # Seed logs idempotently
    existing_log_count = (
        await db.execute(select(func.count(LogEntry.id)).where(LogEntry.project_id == proj.id))
    ).scalar_one()
    if existing_log_count == 0:
        now = utcnow()
        sample_logs = [
            (
                "auth",
                45,
                "INFO",
                "Verified session token for checkout customer",
                "tr_9b77a0",
                {"route": "/api/auth/verify", "duration_ms": 14, "status_code": 200},
            ),
            (
                "payment",
                42,
                "INFO",
                "Checkout charge authorized successfully",
                "tr_9b77a0",
                {
                    "route": "/api/checkout",
                    "duration_ms": 182,
                    "status_code": 200,
                    "pool_size": 20,
                    "pool_in_use": 7,
                },
            ),
            (
                "notification",
                41,
                "INFO",
                "Queued order receipt email job",
                "tr_9b77a0",
                {"route": "/api/notify", "duration_ms": 22, "status_code": 202},
            ),
            (
                "payment",
                25,
                "WARNING",
                "Database connection pool utilization high during checkout spike",
                "tr_9b77a1",
                {
                    "route": "/api/checkout",
                    "duration_ms": 1940,
                    "status_code": 200,
                    "pool_size": 20,
                    "pool_in_use": 19,
                },
            ),
            (
                "payment",
                20,
                "ERROR",
                "Timeout acquiring database connection from pool",
                "tr_9b77a2",
                {
                    "request_id": "req_801",
                    "route": "/api/checkout",
                    "status_code": 500,
                    "duration_ms": 5004,
                    "pool_size": 20,
                    "pool_in_use": 20,
                    "wait_queue_depth": 14,
                },
            ),
            (
                "payment",
                18,
                "ERROR",
                "HTTP 500 returned to client on POST /api/checkout after upstream storage wait",
                "tr_9b77a2",
                {
                    "request_id": "req_801",
                    "route": "/api/checkout",
                    "status_code": 500,
                    "duration_ms": 5011,
                    "error_code": "DB_POOL_WAIT_TIMEOUT",
                },
            ),
            (
                "auth",
                16,
                "INFO",
                "Token refresh completed within SLA",
                "tr_9b77a3",
                {"route": "/api/auth/refresh", "duration_ms": 19, "status_code": 200},
            ),
            (
                "payment",
                12,
                "ERROR",
                "Timeout acquiring database connection from pool",
                "tr_9b77a4",
                {
                    "request_id": "req_814",
                    "route": "/api/checkout",
                    "status_code": 500,
                    "duration_ms": 5002,
                    "pool_size": 20,
                    "pool_in_use": 20,
                    "wait_queue_depth": 18,
                },
            ),
            (
                "payment",
                9,
                "ERROR",
                "Failed to persist refund ledger entry: connection wait exceeded 5000ms",
                "tr_9b77a5",
                {
                    "request_id": "req_829",
                    "route": "/api/refunds",
                    "status_code": 500,
                    "duration_ms": 5008,
                    "pool_size": 20,
                    "pool_in_use": 20,
                },
            ),
            (
                "payment",
                6,
                "INFO",
                "Checkout charge authorized successfully",
                "tr_9b77a6",
                {
                    "route": "/api/checkout",
                    "duration_ms": 310,
                    "status_code": 200,
                    "pool_size": 20,
                    "pool_in_use": 15,
                },
            ),
            (
                "notification",
                5,
                "INFO",
                "Webhook delivery succeeded for order evt_4412",
                "tr_9b77a6",
                {"route": "/webhooks/dispatch", "duration_ms": 48, "status_code": 200},
            ),
        ]
        for svc_slug, mins_ago, level, msg, trace_id, attrs in sample_logs:
            svc = services_map[svc_slug]
            db.add(
                LogEntry(
                    project_id=proj.id,
                    service_id=svc.id,
                    service_name=svc.slug,
                    timestamp=now - timedelta(minutes=mins_ago),
                    level=level,
                    message=msg,
                    trace_id=trace_id,
                    attributes=attrs,
                    source_name="seed",
                )
            )
        await db.commit()

    # Seed runbook document idempotently
    existing_doc = (
        await db.execute(
            select(Document).where(
                Document.project_id == proj.id,
                Document.filename == "payment-runbook.md",
            )
        )
    ).scalar_one_or_none()
    if not existing_doc:
        ctx = ProjectContext(
            organization_id=org.id,
            project_id=proj.id,
            project_slug=proj.slug,
            project_name=proj.name,
            auth_source="session",
            user_id=user.id,
            role="owner",
        )
        await upload_and_index_document_service(
            ctx,
            db,
            filename="payment-runbook.md",
            content_type="text/markdown",
            raw_bytes=PAYMENT_RUNBOOK_MD.encode("utf-8"),
            settings=settings,
            embedding_provider=embedding_provider,
        )

    return {
        "user_email": user.email,
        "organization_id": str(org.id),
        "project_id": str(proj.id),
        "project_slug": proj.slug,
    }


async def _main() -> None:
    configure_logging()
    settings = get_settings()
    session_factory = get_session_factory()
    async with session_factory() as db:
        result = await seed_demo_data(db, settings)
        logger.info("Seeded demo environment: %s", result)


if __name__ == "__main__":
    asyncio.run(_main())
