# OpsMate Architecture

OpsMate is a multi-tenant AI debugging and incident-investigation platform designed around **one shared backend service layer** serving two clients:

1. **Web Application** (`apps/web`, Next.js 16 App Router) with an internal LLM investigation agent (`apps/api/app/agent/runner.py`).
2. **External MCP Server** (`apps/api/app/mcp/server.py`, official MCP Python SDK `mcp==2.4.1`) mounted over Streamable HTTP at `/mcp`.

## High-Level Data & Tool Flow

```text
  Browser (Next.js UI :3000)                  Claude Code / MCP Client
            │                                            │
   Same-origin /ops-api/* proxy               Bearer mcp_... @ /mcp
            │                                            │
            ▼                                            ▼
┌───────────────────────────────┐        ┌───────────────────────────────┐
│ FastAPI HTTP API (/api/v1/*)  │        │ Streamable HTTP MCP Server    │
│ + Internal Bounded Agent      │        │ (OpsMateTokenVerifier + JWT/  │
│   (max 6 iters / 8 tools)     │        │  ProjectContext claims)       │
└───────────────┬───────────────┘        └───────────────┬───────────────┘
                │                                        │
                └──────────────┬─────────────────────────┘
                               ▼
              ┌─────────────────────────────────┐
              │ Shared Read-Only Tool Registry  │
              │ & Canonical Service Layer       │
              │  • list_services_service        │
              │  • search_logs_service          │
              │  • check_service_health_service │
              │  • search_runbooks_service      │
              └────────────────┬────────────────┘
                               │
           ┌───────────────────┼───────────────────┐
           ▼                   ▼                   ▼
   PostgreSQL + pgvector   HTTP Health        Local / API
   (Logs, Services, Docs,  Probe (SSRF-       Embeddings
    Chunks, Conversations) guarded httpx)     (FastEmbed /
                                              OpenAI / Ollama)
```

## Monorepo Layout

- `apps/api/`: FastAPI REST API, SQLAlchemy 2.x async ORM, Alembic migrations, log ingestion & `LogProvider` abstraction (`PostgresLogProvider`), RAG pipeline (`extractor.py`, `chunker.py`, `embeddings.py`), bounded investigation agent (`runner.py`, `tools.py`), and Streamable HTTP MCP server (`mcp/server.py`).
- `apps/web/`: Next.js 16 TypeScript + Tailwind CSS v4 frontend with a runtime `/ops-api/[...path]` reverse-proxy route handler for same-origin `HttpOnly` cookie sessions.
- `infra/demo-service/`: Lightweight FastAPI demo target exposing deterministic `/health/payment` (`degraded`), `/health/auth` (`healthy`), and `/health/notification` (`healthy`) endpoints.

## Core Data Model (13 Tables)

- **Identity & Tenancy**: `users`, `organizations`, `organization_memberships` (`owner`, `admin`, `member`), `projects`.
- **Service Registry & Telemetry**: `services` (per-project unique slug, allow-listed `health_check_url`, cached health status/latency), `ingestion_api_keys` (SHA-256 hashed), `logs` (structured message, level, timestamp, `trace_id`, JSONB `attributes`, `service_id`).
- **RAG Knowledge Base**: `documents` (`pending`, `processing`, `ready`, `failed`, randomized file storage paths) and `document_chunks` (`vector(384)` column indexed via pgvector HNSW cosine similarity).
- **Investigations & Audit**: `conversations`, `messages` (stores structured `metadata.evidence`), `tool_executions` (records both `source="web_agent"` and `source="mcp"` tool invocations), and `mcp_access_tokens` (SHA-256 hashed, scoped).

## Provider Abstractions

- **Logs (`app/providers/logs.py`)**: `LogProvider` protocol implemented by `PostgresLogProvider`, supporting future ClickHouse/Loki/CloudWatch backends without changing tool or MCP schemas.
- **Embeddings (`app/providers/embeddings.py`)**: `FastEmbedEmbeddingProvider` (default local ONNX `sentence-transformers/all-MiniLM-L6-v2`, 384 dims — zero API key required), `OpenAIEmbeddingProvider`, and `OllamaEmbeddingProvider`. Vector dimensions are checked against `EMBEDDING_DIMENSION`.
- **LLM (`app/providers/llm.py`)**: `OpenAICompatibleLLMProvider` (OpenAI, OpenRouter, Ollama `/v1`, LiteLLM proxy) and `AnthropicLLMProvider` (`/v1/messages`). Missing `LLM_API_KEY` raises explicit `LLMConfigError` surfaced as `503 Service Unavailable`—OpsMate never fabricates fake AI findings.
