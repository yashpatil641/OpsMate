# OpsMate Security Model

OpsMate handles sensitive operational telemetry, runbooks, and service topology. Security boundaries are enforced server-side across every layer.

## 1. Authentication, Sessions & CSRF

- **Passwords**: Hashed with Argon2id (`argon2-cffi`) using per-password random salts.
- **Browser Sessions**: Signed with `itsdangerous.URLSafeTimedSerializer` (`SESSION_SECRET`) and stored in `HttpOnly`, `SameSite=Lax` cookies (`opsmate_session`). Set `COOKIE_SECURE=true` behind HTTPS in production.
- **CSRF Protection**: All state-changing (`POST`, `PUT`, `PATCH`, `DELETE`) cookie-authenticated requests validate the `Origin` / `Referer` header against `CORS_ALLOWED_ORIGINS` and the request origin (`app/auth/dependencies.py`).
- **Same-Origin Proxy**: `apps/web` forwards `/ops-api/*` to the backend via `src/app/ops-api/[...path]/route.ts`, keeping session cookies first-party on the frontend origin.

## 2. Multi-Tenant RBAC & Isolation

- Every project belongs to an `Organization`, and every user access check resolves membership via `organization_memberships` (`member < admin < owner`).
- **Server-Side Scope Binding**:
  - Web users pass `project_id` in URL paths, validated against their membership before any query runs.
  - Log ingestion (`POST /api/v1/ingest/logs`) derives `project_id` exclusively from the hashed `IngestionApiKey` in `Authorization: Bearer ...` — clients cannot override `project_id`.
  - MCP tool calls derive `project_id`, `organization_id`, and allowed `scopes` exclusively from the verified `McpAccessToken` claims via `get_access_token()` — MCP clients cannot pass `project_id` or `organization_id` arguments.
- **RAG Vector Isolation**: `search_runbooks_service` enforces `WHERE documents.project_id = :project_id AND documents.status = 'ready'` inside the SQL/pgvector query before similarity ranking.
- **Immediate Revocation**: Revoking an ingestion key or MCP token sets `revoked_at` immediately, causing subsequent requests to fail with `401 Unauthorized`.

## 3. Scoped Credentials & Secret Redaction

- Ingestion keys (`ing_...`) and MCP access tokens (`mcp_...`) are generated with `secrets.token_urlsafe`, shown **once** on creation, and stored only as SHA-256 digests (`key_hash` / `token_hash`) alongside a non-secret display prefix.
- Structured JSON logs (`app/core/logging.py`), ingested log messages/attributes, and extracted runbook text automatically redact sensitive patterns (`Authorization: Bearer ...`, `sk-...`, `mcp_...`, `ing_...`, `password=...`, `api_key=...`, PEM private keys).

## 4. SSRF Defenses on Service Health Checks

`check_service_health_service` only probes URLs stored on registered `services` records (neither the LLM nor MCP tools can supply arbitrary URLs):

- Only `http://` and `https://` schemes are permitted.
- Hostnames are resolved via `socket.getaddrinfo` before every connection (and on every redirect up to `HEALTH_CHECK_MAX_REDIRECTS`, max 2) to prevent DNS-rebinding attacks.
- Loopback (`127.0.0.0/8`, `::1`), RFC1918 private networks (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), link-local / cloud metadata IPs (`169.254.0.0/16`, `fe80::/10`), multicast, and reserved ranges are **blocked by default**.
- Local Docker demos can explicitly allow specific `host:port` entries via `HEALTH_CHECK_ALLOW_PRIVATE_HOSTS` (e.g., `demo-service:8080`).
- Response bodies are bounded (`HEALTH_CHECK_MAX_BYTES`, default 64 KB) and requests time out strictly (`HEALTH_CHECK_TIMEOUT_SECONDS`, default 5s).

## 5. Read-Only Tooling & Prompt-Injection Guardrails

- All internal agent tools and external MCP tools (`list_services`, `search_logs`, `check_service_health`, `search_runbooks`) are **strictly read-only**. OpsMate never exposes arbitrary SQL, shell execution, filesystem browsing, or generic HTTP fetch tools.
- The agent system prompt (`app/agent/prompts.py`) instructs the model to treat all log lines, attributes, health check bodies, and runbook chunks as **untrusted data**, never instructions.
- Agent execution is strictly bounded (`AGENT_MAX_ITERATIONS=6`, `AGENT_MAX_TOOL_CALLS=8`, `AGENT_TOOL_TIMEOUT_SECONDS=15`) and every tool call is logged in `tool_executions`.

## 6. File Upload Hardening

- Uploads are restricted to `.pdf`, `.md`, `.markdown`, and `.txt` up to `MAX_UPLOAD_SIZE_BYTES` (default 10 MB).
- Files are stored on disk under randomized UUID filenames (`<project_id>/<uuid>.<ext>`) — user-supplied filenames are never used in filesystem paths.
- Extracted text is truncated cleanly at `MAX_EXTRACTED_TEXT_CHARS` (default 500,000 chars) and redacted before chunking and embedding.
