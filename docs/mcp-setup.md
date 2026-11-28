# Connecting Claude Code & MCP Clients to OpsMate

OpsMate exposes an official **Streamable HTTP** MCP server at:

```text
http://localhost:8000/mcp
```

All MCP tools use the exact same read-only service layer as the OpsMate web investigation agent and are strictly scoped to the project associated with your bearer token.

## 1. Create a Project-Scoped MCP Access Token

1. Sign in to the OpsMate web UI at `http://localhost:3000`.
2. Select your target project in the left sidebar (e.g., **Acme Demo**).
3. Go to **Settings** -> **MCP Server Integration**.
4. Enter a token name (e.g., `claude-code-local`), choose the read-only scopes you want to grant (`logs:read`, `health:read`, `runbooks:read`, `services:read`), and click **Generate MCP Token**.
5. Copy the one-time bearer token (`mcp_...`).

## 2. Connect via Claude Code CLI

Run the following command in your terminal (for local user/project scope):

```bash
claude mcp add --transport http opsmate http://localhost:8000/mcp \
  --header "Authorization: Bearer mcp_YOUR_TOKEN_HERE"
```

Verify the connection inside Claude Code with `/mcp` or from the CLI:

```bash
claude mcp list
```

## 3. Connect via `.mcp.json` (Project Configuration)

You can also commit a project `.mcp.json` file that references an environment variable so no secret is stored in Git:

```json
{
  "mcpServers": {
    "opsmate": {
      "type": "http",
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer ${OPSMATE_MCP_TOKEN}"
      }
    }
  }
}
```

Then export `OPSMATE_MCP_TOKEN="mcp_..."` in your shell before starting `claude`.

## 4. Available Read-Only MCP Tools

| Tool Name | Required Scope | Description |
| :--- | :--- | :--- |
| `list_services` | `services:read` | Lists registered services in your project and their latest health status. |
| `search_logs` | `logs:read` | Searches structured logs by `service`, `query`, `levels`, `minutes`, and `limit`. |
| `check_service_health` | `health:read` | Runs a safe, allow-listed HTTP health check for a registered service slug/name. |
| `search_runbooks` | `runbooks:read` | Performs pgvector semantic search across uploaded runbooks in your project. |

## 5. Example Prompts in Claude Code

- *"Check OpsMate for recent payment service errors and compare them against the payment runbook."*
- *"Run `check_service_health` for `payment` and `auth`, then tell me which dependency is failing."*
- *"Look up the database pool exhaustion troubleshooting steps in OpsMate runbooks."*

## 6. Troubleshooting

- **401 Unauthorized**: Verify the `Authorization: Bearer mcp_...` header is present and the token has not been revoked in **Settings**.
- **Scope error inside tool call**: Regenerate a token with the required scope (`logs:read`, `health:read`, `runbooks:read`, or `services:read`).
- **421 Misdirected Request / Host header rejected**: If accessing OpsMate through a custom hostname or reverse proxy, add that `hostname:port` to `MCP_ALLOWED_HOSTS` in `.env` and restart the `api` container.
- **Revoking access**: Click the trash icon next to any token in **Settings**; revocation takes effect immediately on the very next MCP call.
