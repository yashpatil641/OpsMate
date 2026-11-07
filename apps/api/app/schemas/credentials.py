from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class IngestionKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class IngestionKeyResponse(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    key_prefix: str
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class IngestionKeyCreatedResponse(IngestionKeyResponse):
    raw_key: str


DEFAULT_MCP_SCOPES = ["logs:read", "health:read", "runbooks:read", "services:read"]


class McpTokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scopes: list[str] = Field(default_factory=lambda: list(DEFAULT_MCP_SCOPES))


class McpTokenResponse(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    token_prefix: str
    scopes: list[str]
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class McpTokenCreatedResponse(McpTokenResponse):
    raw_token: str
