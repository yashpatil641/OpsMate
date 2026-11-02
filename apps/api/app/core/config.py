from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    app_name: str = "OpsMate"

    # Security & sessions
    session_secret: str = "dev-only-insecure-secret-change-in-production"
    session_cookie_name: str = "opsmate_session"
    session_max_age_seconds: int = 604800
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cors_allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    mcp_allowed_hosts: str = "localhost:*,127.0.0.1:*,api:*,api:8000"

    # Database
    database_url: str = "postgresql+asyncpg://opsmate:opsmate_dev_password@localhost:5432/opsmate"
    database_sync_url: str | None = None

    # LLM configuration
    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_timeout_seconds: float = 45.0
    llm_temperature: float = 0.1

    # Embeddings configuration
    embedding_provider: str = "fastembed"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 384
    embedding_api_key: str = ""
    embedding_base_url: str = ""

    # Upload & RAG limits
    upload_dir: str = "./uploads"
    max_upload_size_bytes: int = 10 * 1024 * 1024
    max_extracted_text_chars: int = 500_000
    chunk_target_chars: int = 2000
    chunk_overlap_chars: int = 350

    # Agent limits
    agent_max_tool_calls: int = 8
    agent_max_iterations: int = 6
    agent_tool_timeout_seconds: float = 15.0

    # Health checks & SSRF
    health_check_allow_private_hosts: str = ""
    health_check_timeout_seconds: float = 5.0
    health_check_max_bytes: int = 65536
    health_check_max_redirects: int = 2

    # Rate limit for ingestion (requests per minute per key)
    ingest_rate_limit_per_minute: int = Field(default=120, ge=1)

    # Demo seed settings
    seed_demo_email: str = "demo@opsmate.dev"
    seed_demo_password: str = "DemoPassword123!"
    seed_demo_name: str = "Alex Mercer"
    seed_demo_org_name: str = "Acme Demo"
    seed_demo_project_slug: str = "acme-demo"
    seed_demo_service_host: str = "http://demo-service:8080"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def mcp_allowed_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.mcp_allowed_hosts.split(",") if h.strip()]

    @property
    def allowed_private_health_hosts(self) -> set[str]:
        return {
            h.strip().lower()
            for h in self.health_check_allow_private_hosts.split(",")
            if h.strip()
        }

    @property
    def resolved_sync_database_url(self) -> str:
        if self.database_sync_url:
            return self.database_sync_url
        if self.database_url.startswith("postgresql+asyncpg://"):
            return self.database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        return self.database_url

    @property
    def upload_path(self) -> Path:
        return Path(self.upload_dir)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
