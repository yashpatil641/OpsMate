import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, request_id_ctx
from app.db.session import get_session_factory
from app.mcp.server import build_mcp_asgi_app, create_mcp_server

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging()

    mcp_server = create_mcp_server(cfg)
    mcp_app = build_mcp_asgi_app(mcp_server, cfg)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        cfg.upload_path.mkdir(parents=True, exist_ok=True)
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(
        title="OpsMate API",
        version="0.1.0",
        description="AI-powered application debugging and incident-investigation assistant",
        lifespan=lifespan,
    )
    app.state.mcp_server = mcp_server

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-ID",
            "Mcp-Session-Id",
            "MCP-Protocol-Version",
        ],
        expose_headers=["Mcp-Session-Id", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next) -> Response:
        req_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_ctx.reset(token)

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "opsmate-api"}

    @app.get("/ready", tags=["system"])
    async def ready() -> Response:
        try:
            session_factory = get_session_factory()
            async with session_factory() as db:
                await db.execute(text("SELECT 1"))
            return Response(
                content='{"status":"ready","database":"connected","mcp":"/mcp"}',
                media_type="application/json",
                status_code=200,
            )
        except Exception as exc:
            logger.warning("Readiness check failed: %s", exc)
            return Response(
                content='{"status":"not_ready","database":"unavailable"}',
                media_type="application/json",
                status_code=503,
            )

    app.include_router(api_router)
    # Mount Streamable HTTP MCP app at "/" LAST so /health, /ready, and /api/v1/* match first
    # while /mcp is served directly without path-doubling or 307 redirects.
    app.mount("/", mcp_app)
    return app


app = create_app()
