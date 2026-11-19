import hashlib
import math
import re
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.db.session as db_session_module
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.main import create_app


class DeterministicTestEmbeddingProvider:
    """Fast deterministic 384-d semantic token-hash embedding provider for unit/integration tests."""

    dimension: int = 384

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        tokens = re.findall(r"[a-z0-9_]+", text.lower())
        if not tokens:
            vec[0] = 1.0
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:2], "big") % self.dimension
            sign = 1.0 if (digest[2] % 2 == 0) else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        session_secret="test-session-secret-32-chars-minimum-ok",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        upload_dir=str(tmp_path / "uploads"),
        llm_provider="openai",
        llm_model="gpt-4o-mini",
        llm_api_key="",
        embedding_provider="fastembed",
        embedding_dimension=384,
        health_check_allow_private_hosts="demo-service:8080",
        mcp_allowed_hosts="localhost:*,127.0.0.1:*,testserver,test",
        cors_allowed_origins="http://localhost:3000,http://testserver",
    )


@pytest.fixture()
async def db_session_factory(
    test_settings: Settings,
) -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    engine = create_async_engine(test_settings.database_url, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    old_engine = db_session_module._engine
    old_factory = db_session_module._session_factory
    db_session_module._engine = engine
    db_session_module._session_factory = factory
    try:
        yield factory
    finally:
        db_session_module._engine = old_engine
        db_session_module._session_factory = old_factory
        await engine.dispose()


@pytest.fixture()
async def app_instance(
    test_settings: Settings,
    db_session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.mcp.server.get_settings", lambda: test_settings)
    fake_embedder = DeterministicTestEmbeddingProvider()
    monkeypatch.setattr(
        "app.services.documents_svc.get_embedding_provider", lambda _s: fake_embedder
    )

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings

    async def _override_db() -> AsyncGenerator[AsyncSession, None]:
        async with db_session_factory() as session:
            yield session

    from app.db.session import get_db

    app.dependency_overrides[get_db] = _override_db

    yield app


@pytest.fixture()
async def client(app_instance) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app_instance)
    async with AsyncClient(transport=transport, base_url="http://localhost:8000") as ac:
        yield ac


async def register_and_login(
    client: AsyncClient, *, email: str, password: str = "StrongPass123!", name: str = "Tester"
) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": name},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["user"]
