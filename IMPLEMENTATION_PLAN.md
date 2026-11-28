# OpsMate Implementation Plan

This checklist tracks the end-to-end build of **OpsMate**, an AI-powered application debugging and incident-investigation assistant with both a Next.js web application and a Streamable HTTP MCP server backed by a shared Python service layer.

## Phase 1 — Foundation & Multi-Tenant Auth
- [x] Inspect workspace and verify official MCP Python SDK v2 (`mcp>=2.4`) and Claude Code HTTP MCP configuration format.
- [x] Initialize monorepo layout (`apps/api`, `apps/web`, `infra/demo-service`, `docs`, `docker-compose.yml`, `.env.example`, `README.md`).
- [x] Set up FastAPI app (`apps/api`) with pinned dependencies in `pyproject.toml`, structured logging with secret redaction, request IDs, and `/health` + `/ready` endpoints.
- [x] Configure PostgreSQL + `pgvector` via SQLAlchemy 2.x (async) and Alembic migrations covering all core tables (`users`, `organizations`, `organization_memberships`, `projects`, `services`, `ingestion_api_keys`, `logs`, `documents`, `document_chunks`, `conversations`, `messages`, `tool_executions`, `mcp_access_tokens`).
- [x] Implement Argon2 password hashing (`argon2-cffi`), HttpOnly signed session cookies, origin/CSRF checks on cookie-authenticated mutations, and centralized organization/project RBAC (`owner`, `admin`, `member`).
- [x] Implement auth, organization, and project routes (`/api/v1/auth/*`, `/api/v1/organizations*`, `/api/v1/projects*`).

## Phase 2 — Services, Ingestion Keys, Logs & Dashboard
- [x] Implement Service CRUD and safe `check_service_health` service with SSRF protections (HTTP/HTTPS only, private/loopback/metadata IP blocking, DNS resolution re-check, bounded timeout/size/redirects, explicit dev allowlist for local demo service).
- [x] Implement `ingestion_api_keys` (prefix + SHA-256 hash at rest, show raw token once, immediate revocation).
- [x] Implement native `LogProvider` protocol and PostgreSQL `PostgresLogProvider` + `search_logs_service`.
- [x] Implement `POST /api/v1/ingest/logs` (single/batch events, rate limiting, strict size limits, secret redaction) and `POST /api/v1/projects/{project_id}/logs/import` (JSON array / NDJSON upload).
- [x] Implement `GET /api/v1/projects/{project_id}/logs`, `GET /api/v1/projects/{project_id}/logs/{log_id}`, and `GET /api/v1/projects/{project_id}/overview` with real aggregate data.

## Phase 3 — Runbook & Documentation RAG
- [x] Implement secure file upload (`PDF`, `.md`, `.txt`) with size/content-type limits and randomized storage filenames.
- [x] Implement text extraction (`pypdf` for PDF with page numbers, UTF-8 decoding for MD/TXT), secret redaction, and predictable overlapping chunking.
- [x] Implement `EmbeddingProvider` abstraction (`fastembed` local ONNX default for `all-MiniLM-L6-v2` at 384 dims, plus `openai`/compatible API and `ollama`) with dimension consistency validation.
- [x] Store chunks + `pgvector` embeddings and implement project-scoped `search_runbooks_service`.
- [x] Wire document upload, status tracking (`pending`, `processing`, `ready`, `failed`), listing, and deletion routes.

## Phase 4 — Internal Investigation Agent
- [x] Implement `LLMProvider` adapter (OpenAI-compatible / Anthropic / OpenRouter / Ollama) with explicit configuration error handling (no fake answers).
- [x] Build read-only tool registry (`search_logs`, `check_service_health`, `search_runbooks`, `list_services`) with Pydantic argument validation and server-injected `ProjectContext`.
- [x] Implement bounded agent loop (max 8 tool calls/turn, max 6 iterations, prompt-injection-resistant system prompt, structured evidence citations, persisted `tool_executions`).
- [x] Implement conversations and messages routes (`/api/v1/projects/{project_id}/conversations*`).

## Phase 5 — MCP Server (Streamable HTTP)
- [x] Implement `mcp_access_tokens` CRUD (create with show-once raw token, hash at rest, immediate revocation).
- [x] Integrate official MCP Python SDK (`MCPServer` / `streamable_http_app`) mounted on FastAPI at `/mcp` with `session_manager.run()` in app lifespan.
- [x] Implement `TokenVerifier` backed by `mcp_access_tokens` hash lookup, scope checking, and server-side `ProjectContext` injection via `get_access_token()`.
- [x] Expose `search_logs`, `check_service_health`, `search_runbooks`, and `list_services` via the exact shared service layer and record `tool_executions` with `source="mcp"`.

## Phase 6 — Frontend, Demo Environment, Docs & Verification
- [x] Build Next.js App Router + TypeScript + Tailwind UI (`Overview`, `Investigations`, `Services`, `Logs`, `Knowledge`, `Settings`, `Onboarding`, `Login`/`Register`) with real API integration, loading/empty/error states, expandable investigation timelines, and copyable MCP/ingestion setup snippets.
- [x] Build `infra/demo-service` and idempotent `app.seed_demo` script seeding `Acme Demo` / `acme-demo` (`payment`, `auth`, `notification`), realistic payment connection-pool exhaustion incident logs, `payment-runbook.md`, and a second isolated org/project for security tests.
- [x] Write backend pytest suite (auth, RBAC, tenant isolation across APIs/RAG/agent/MCP, SSRF defenses, log ingestion/search, RAG pipeline, agent tool loop with mock LLM, MCP Streamable HTTP discovery/auth/revocation).
- [x] Write `README.md`, `.env.example`, `docs/architecture.md`, `docs/security.md`, `docs/mcp-setup.md`.
- [x] Run backend tests, frontend typecheck/build, and full Docker Compose smoke test; fix `VectorType` pgvector `comparator_factory` issue uncovered by live PostgreSQL smoke test.
