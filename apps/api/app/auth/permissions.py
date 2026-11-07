from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

ROLE_RANK: dict[str, int] = {
    "member": 1,
    "admin": 2,
    "owner": 3,
}


def has_min_role(role: str, min_role: str) -> bool:
    return ROLE_RANK.get(role, 0) >= ROLE_RANK.get(min_role, 99)


@dataclass(frozen=True)
class ProjectContext:
    """Server-resolved tenant/project authorization context.

    Every shared service function requires a ProjectContext created from a verified
    session, ingestion key, or MCP access token — never from untrusted client/LLM inputs.
    """

    organization_id: UUID
    project_id: UUID
    project_slug: str
    project_name: str
    auth_source: Literal["session", "ingestion_key", "mcp_token"]
    user_id: UUID | None = None
    role: str | None = None
    scopes: list[str] = field(default_factory=list)
    token_id: UUID | None = None

    def has_scope(self, scope: str) -> bool:
        if self.auth_source == "session":
            return True
        return scope in self.scopes
