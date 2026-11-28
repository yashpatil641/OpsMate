# OpsMate

**OpsMate** is an AI-powered application debugging and incident-investigation assistant. It combines a multi-tenant web investigation workspace with a **Streamable HTTP MCP server** so engineers can investigate production issues either in the browser or directly from **Claude Code** using the exact same project-scoped logs, runbooks, and service health checks.

## Key Capabilities

- **Web Investigation Console**: Chat-based incident investigation assistant backed by bounded, read-only tool calling (`search_logs`, `check_service_health`, `search_runbooks`, `list_services`) with expandable tool timelines and clickable evidence citations.
- **Streamable HTTP MCP Server (`/mcp`)**: Built with the official MCP Python SDK (`mcp==2.4.1`) and scoped SHA-256 bearer tokens so Claude Code and other MCP clients can query the exact same shared service layer.
- **Log Ingestion & Explorer**: Project-scoped `Authorization: Bearer ing_...` HTTP ingestion (`POST /api/v1/ingest/logs`), bulk JSON/NDJSON upload, automatic secret redaction, rate limiting, and filterable log exploration.
- **Runbook & Knowledge Base RAG**: Upload `.pdf`, `.md`, and `.txt` runbooks, extract/chunk text safely, embed with local ONNX `fastembed` (`all-MiniLM-L6-v2`, 384-d) or OpenAI/Ollama, and search via PostgreSQL `pgvector`.
- **SSRF-Hardened Service Health Checks**: Allow-listed service registry with private/loopback/metadata IP blocking, DNS re-validation, and bounded HTTP probes.
- **Multi-Tenant Security**: Organizations, Projects, `owner`/`admin`/`member` RBAC, Argon2id passwords, signed `HttpOnly` cookies, CSRF origin validation, and strict SQL/vector tenant isolation.

## Prerequisites

- **Docker & Docker Compose** (recommended for full stack with PostgreSQL + `pgvector`)
- **Optional for local development without Docker**: Python 3.11+ (`uv`), Node.js 20+, PostgreSQL 16 with `pgvector`
- **LLM API Key (Optional for Ingestion/MCP/Demo, Required for Web AI Chat)**: Set `LLM_API_KEY` in `.env` (OpenAI, Anthropic, OpenRouter) or configure `LLM_PROVIDER=ollama`. Without an LLM key, OpsMate still runs the full dashboard, log explorer, service health checks, RAG search, and MCP server, and returns an explicit configuration notice when AI chat is invoked.

## Quick Start (Docker Compose)

1. **Configure environment variables**:

   ```bash
   cp .env.example .env
   ```

   Edit `.env` to set a strong `SESSION_SECRET` and (optionally) `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY`. **Never commit `.env`.**

2. **Start the full stack** (`postgres`, `demo-service`, `api`, `web`):

   ```bash
   docker compose up --build -d
   ```

3. **Run database migrations and seed the demo incident**:

   ```bash
   docker compose exec api alembic upgrade head
   docker compose exec api python -m app.seed_demo
   ```

4. **Open OpsMate**:
   - Web App: `http://localhost:3000`
   - FastAPI Health / Docs: `http://localhost:8000/health` · `http://localhost:8000/docs`
   - MCP Endpoint (Streamable HTTP): `http://localhost:8000/mcp`

5. **Sign in with the seeded demo account**:
   - Email: `demo@opsmate.dev`
   - Password: `DemoPassword123!`
   - Pre-seeded workspace: **Acme Demo** (`acme-demo`) with services (`payment`, `auth`, `notification`), a realistic payment DB connection-pool exhaustion incident in the logs, and an indexed `payment-runbook.md` runbook.

## Connecting Claude Code via MCP

See [docs/mcp-setup.md](docs/mcp-setup.md) for full details. Quick summary:

1. In the OpsMate web UI, open **Settings** -> **MCP Server Integration** and generate a token (`mcp_...`).
2. Add OpsMate to Claude Code:

   ```bash
   claude mcp add --transport http opsmate http://localhost:8000/mcp \
     --header "Authorization: Bearer mcp_YOUR_TOKEN_HERE"
   ```

## Local Development & Running Tests

### Backend (`apps/api`)

```bash
cd apps/api
uv sync --extra dev
uv run pytest -v
uv run ruff check app tests
```

### Frontend (`apps/web`)

```bash
cd apps/web
npm install
npm run typecheck
npm run build
```

## Documentation

- [Architecture Overview](docs/architecture.md)
- [Security Model & Tenant Isolation](docs/security.md)
- [MCP & Claude Code Setup Guide](docs/mcp-setup.md)
- [Implementation Plan](IMPLEMENTATION_PLAN.md)
