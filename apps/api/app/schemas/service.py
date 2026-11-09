from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from uuid import UUID

from pydantic import BaseModel, Field


def mask_sensitive_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    if not parsed.query:
        return url
    sensitive = ("token", "key", "secret", "password", "auth", "sig", "signature")
    masked_params = []
    for k, v in parse_qsl(parsed.query, keep_blank_values=True):
        if any(s in k.lower() for s in sensitive):
            masked_params.append((k, "REDACTED"))
        else:
            masked_params.append((k, v))
    return urlunparse(parsed._replace(query=urlencode(masked_params)))


class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str | None = Field(default=None, min_length=1, max_length=120, pattern=r"^[a-z0-9-]+$")
    description: str | None = Field(default=None, max_length=1000)
    health_check_url: str | None = Field(default=None, max_length=1024)
    health_check_enabled: bool = True


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    health_check_url: str | None = Field(default=None, max_length=1024)
    health_check_enabled: bool | None = None


class ServiceResponse(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    slug: str
    description: str | None
    health_check_url: str | None
    health_check_enabled: bool
    last_health_status: str
    last_health_checked_at: datetime | None
    last_health_latency_ms: int | None
    last_health_summary: str | None
    created_at: datetime
    updated_at: datetime


class HealthCheckResult(BaseModel):
    service_id: UUID
    service_slug: str
    service_name: str
    status: str
    latency_ms: int | None
    summary: str
    checked_at: datetime
