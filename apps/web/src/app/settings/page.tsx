"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Building2, Copy, KeyRound, Plus, ShieldCheck, Terminal, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useOps } from "@/components/OpsProvider";
import { ApiError, PUBLIC_API_BASE, apiFetch } from "@/lib/api";
import type {
  IngestionKey,
  IngestionKeyCreated,
  McpToken,
  McpTokenCreated,
  Organization,
  Project,
} from "@/lib/types";

const MCP_SCOPES = [
  { id: "logs:read", label: "logs:read", desc: "Search and read project logs" },
  { id: "health:read", label: "health:read", desc: "Run allow-listed service health checks" },
  { id: "runbooks:read", label: "runbooks:read", desc: "Semantic search over indexed runbooks" },
  { id: "services:read", label: "services:read", desc: "List registered project services" },
];

export default function SettingsPage() {
  const { organizations, activeProject, refreshWorkspace, setActiveProjectId, notify } = useOps();

  const [orgName, setOrgName] = useState("");
  const [selectedOrgId, setSelectedOrgId] = useState(organizations[0]?.id || "");
  const [projectName, setProjectName] = useState("");
  const [projectDesc, setProjectDesc] = useState("");

  const [ingestionKeys, setIngestionKeys] = useState<IngestionKey[]>([]);
  const [newKeyName, setNewKeyName] = useState("");
  const [createdKey, setCreatedKey] = useState<IngestionKeyCreated | null>(null);

  const [mcpTokens, setMcpTokens] = useState<McpToken[]>([]);
  const [newTokenName, setNewTokenName] = useState("");
  const [selectedScopes, setSelectedScopes] = useState<string[]>(MCP_SCOPES.map((s) => s.id));
  const [createdToken, setCreatedToken] = useState<McpTokenCreated | null>(null);

  const [busy, setBusy] = useState(false);

  const canAdmin = activeProject?.role === "owner" || activeProject?.role === "admin";
  const effectiveOrgId = selectedOrgId || organizations[0]?.id || "";

  const loadCredentials = useCallback(async () => {
    if (!activeProject || !canAdmin) {
      setIngestionKeys([]);
      setMcpTokens([]);
      return;
    }
    try {
      const [keys, tokens] = await Promise.all([
        apiFetch<IngestionKey[]>(`/projects/${activeProject.id}/ingestion-keys`),
        apiFetch<McpToken[]>(`/projects/${activeProject.id}/mcp-tokens`),
      ]);
      setIngestionKeys(keys);
      setMcpTokens(tokens);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to load project credentials.");
    }
  }, [activeProject, canAdmin, notify]);

  useEffect(() => {
    void loadCredentials();
  }, [loadCredentials]);

  async function handleCreateOrg(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const org = await apiFetch<Organization>("/organizations", {
        method: "POST",
        body: JSON.stringify({ name: orgName }),
      });
      setSelectedOrgId(org.id);
      setOrgName("");
      await refreshWorkspace();
      notify("success", `Created organization "${org.name}".`);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to create organization.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateProject(e: React.FormEvent) {
    e.preventDefault();
    if (!effectiveOrgId) return;
    setBusy(true);
    try {
      const proj = await apiFetch<Project>(`/organizations/${effectiveOrgId}/projects`, {
        method: "POST",
        body: JSON.stringify({ name: projectName, description: projectDesc || null }),
      });
      setProjectName("");
      setProjectDesc("");
      await refreshWorkspace();
      setActiveProjectId(proj.id);
      notify("success", `Created project "${proj.name}".`);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to create project.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateIngestionKey(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProject) return;
    setBusy(true);
    try {
      const created = await apiFetch<IngestionKeyCreated>(
        `/projects/${activeProject.id}/ingestion-keys`,
        {
          method: "POST",
          body: JSON.stringify({ name: newKeyName }),
        }
      );
      setCreatedKey(created);
      setNewKeyName("");
      await loadCredentials();
      notify("success", `Created ingestion key "${created.name}".`);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to create ingestion key.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRevokeIngestionKey(id: string) {
    if (!activeProject) return;
    try {
      await apiFetch(`/projects/${activeProject.id}/ingestion-keys/${id}`, {
        method: "DELETE",
      });
      notify("success", "Ingestion key revoked.");
      await loadCredentials();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to revoke key.");
    }
  }

  async function handleCreateMcpToken(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProject) return;
    if (selectedScopes.length === 0) {
      notify("error", "Select at least one read-only MCP scope.");
      return;
    }
    setBusy(true);
    try {
      const created = await apiFetch<McpTokenCreated>(
        `/projects/${activeProject.id}/mcp-tokens`,
        {
          method: "POST",
          body: JSON.stringify({ name: newTokenName, scopes: selectedScopes }),
        }
      );
      setCreatedToken(created);
      setNewTokenName("");
      await loadCredentials();
      notify("success", `Created MCP access token "${created.name}".`);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to create MCP token.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRevokeMcpToken(id: string) {
    if (!activeProject) return;
    try {
      await apiFetch(`/projects/${activeProject.id}/mcp-tokens/${id}`, {
        method: "DELETE",
      });
      notify("success", "MCP access token revoked.");
      await loadCredentials();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to revoke MCP token.");
    }
  }

  function toggleScope(scopeId: string) {
    setSelectedScopes((prev) =>
      prev.includes(scopeId) ? prev.filter((s) => s !== scopeId) : [...prev, scopeId]
    );
  }

  const mcpUrl = `${PUBLIC_API_BASE}/mcp`;
  const tokenPlaceholder = createdToken ? createdToken.raw_token : "<YOUR_OPSMATE_MCP_TOKEN>";

  const claudeCliSnippet = `claude mcp add --transport http opsmate ${mcpUrl} \\
  --header "Authorization: Bearer ${tokenPlaceholder}"`;

  const mcpJsonSnippet = JSON.stringify(
    {
      mcpServers: {
        opsmate: {
          type: "http",
          url: mcpUrl,
          headers: {
            Authorization: createdToken
              ? `Bearer ${createdToken.raw_token}`
              : "Bearer ${OPSMATE_MCP_TOKEN}",
          },
        },
      },
    },
    null,
    2
  );

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl space-y-6">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#2CE5B5]">
            Tenant & Credential Controls
          </span>
          <h1 className="mt-1 text-2xl font-normal tracking-[-0.03em] text-[#EEF3F1]">
            Settings & Integrations
          </h1>
          <p className="mt-1 text-sm text-[#869992]">
            Manage organizations, projects, scoped ingestion keys, and Claude Code MCP tokens.
          </p>
        </div>

        {/* Organizations & Projects */}
        <section className="space-y-5 rounded-xl border border-[#1A2420] bg-[#0C1210]/95 p-6">
          <div className="flex items-center gap-2 border-b border-[#18221E] pb-3">
            <Building2 className="h-4 w-4 text-[#2CE5B5]" />
            <h2 className="text-sm font-medium text-[#EEF3F1]">Organizations & Projects</h2>
          </div>

          <div className="grid gap-6 md:grid-cols-2">
            <form onSubmit={handleCreateOrg} className="space-y-3">
              <h3 className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]">
                Create Organization
              </h3>
              <div className="flex gap-2">
                <input
                  type="text"
                  required
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  placeholder="Acme Platform"
                  className="ops-input flex-1 rounded-md px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  disabled={busy}
                  className="inline-flex items-center gap-1 rounded-md border border-[#22302B] bg-[#101815] px-3.5 py-2 text-xs font-medium text-[#EEF3F1] hover:border-[#2CE5B5]/40 hover:text-[#7CFFD9]"
                >
                  <Plus className="h-3.5 w-3.5" /> Create
                </button>
              </div>
            </form>

            <form onSubmit={handleCreateProject} className="space-y-3">
              <h3 className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]">
                Create Project
              </h3>
              <div className="grid gap-2 sm:grid-cols-2">
                <select
                  value={effectiveOrgId}
                  onChange={(e) => setSelectedOrgId(e.target.value)}
                  className="ops-input rounded-md px-3 py-2 text-xs"
                >
                  {organizations.map((o) => (
                    <option key={o.id} value={o.id} className="bg-[#0C1210]">
                      {o.name} ({o.role})
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  required
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  placeholder="Payments API"
                  className="ops-input rounded-md px-3 py-2 text-xs"
                />
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={projectDesc}
                  onChange={(e) => setProjectDesc(e.target.value)}
                  placeholder="Optional description"
                  className="ops-input flex-1 rounded-md px-3 py-2 text-xs"
                />
                <button
                  type="submit"
                  disabled={busy || !effectiveOrgId}
                  className="inline-flex items-center gap-1 rounded-md bg-[#2CE5B5] px-3.5 py-2 text-xs font-semibold text-[#05130E] hover:bg-[#49F2C6] disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" /> Create project
                </button>
              </div>
            </form>
          </div>
        </section>

        {/* Ingestion API Keys */}
        {activeProject && (
          <section className="space-y-4 rounded-xl border border-[#1A2420] bg-[#0C1210]/95 p-6">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#18221E] pb-3">
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-[#2CE5B5]" />
                <h2 className="text-sm font-medium text-[#EEF3F1]">
                  Log Ingestion API Keys ({activeProject.name})
                </h2>
              </div>
              <span className="font-mono text-[10px] uppercase tracking-wider text-[#6B7E77]">
                Scoped to this project
              </span>
            </div>

            {!canAdmin ? (
              <p className="text-xs text-[#7D948D]">
                Only organization owners and admins can manage ingestion keys.
              </p>
            ) : (
              <>
                <form onSubmit={handleCreateIngestionKey} className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    required
                    value={newKeyName}
                    onChange={(e) => setNewKeyName(e.target.value)}
                    placeholder="fluentbit-prod-collector"
                    className="ops-input min-w-52 flex-1 rounded-md px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-md bg-[#2CE5B5] px-4 py-2 text-xs font-semibold text-[#05130E] hover:bg-[#49F2C6]"
                  >
                    Create ingestion key
                  </button>
                </form>

                {createdKey && (
                  <div className="space-y-2 rounded-lg border border-[#4D3B16] bg-[#181309] p-3.5 text-xs text-[#FCE6B0]">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">
                        Save this ingestion key now — it is SHA-256 hashed at rest and shown once:
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard.writeText(createdKey.raw_key);
                          notify("success", "Copied ingestion key.");
                        }}
                        className="inline-flex items-center gap-1 rounded border border-[#5C461B] bg-[#0E0B05] px-2.5 py-1 text-[11px] font-medium text-[#FCE6B0]"
                      >
                        <Copy className="h-3 w-3" /> Copy
                      </button>
                    </div>
                    <code className="block break-all font-mono font-semibold text-[#2CE5B5]">
                      {createdKey.raw_key}
                    </code>
                  </div>
                )}

                {ingestionKeys.length > 0 && (
                  <div className="overflow-x-auto rounded-lg border border-[#18221E]">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-[#18221E] bg-[#090E0C] font-mono text-[10px] uppercase tracking-wider text-[#6F827B]">
                        <tr>
                          <th className="px-3.5 py-2.5">Name</th>
                          <th className="px-3.5 py-2.5">Prefix</th>
                          <th className="px-3.5 py-2.5">Last Used</th>
                          <th className="px-3.5 py-2.5">Status</th>
                          <th className="px-3.5 py-2.5 text-right">Revoke</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#151F1B]">
                        {ingestionKeys.map((k) => (
                          <tr key={k.id} className="hover:bg-[#101815]">
                            <td className="px-3.5 py-2.5 font-medium text-[#EEF3F1]">{k.name}</td>
                            <td className="px-3.5 py-2.5 font-mono text-[#8EA19A]">
                              {k.key_prefix}…
                            </td>
                            <td className="px-3.5 py-2.5 font-mono text-[11px] text-[#6B7E77]">
                              {k.last_used_at ? new Date(k.last_used_at).toLocaleString() : "Never"}
                            </td>
                            <td className="px-3.5 py-2.5">
                              {k.revoked_at ? (
                                <span className="rounded border border-[#5A2024] bg-[#240D0F] px-2 py-0.5 font-mono text-[10px] uppercase text-[#FF6B73]">
                                  Revoked
                                </span>
                              ) : (
                                <span className="rounded border border-[#1A4A3C] bg-[#0B231C] px-2 py-0.5 font-mono text-[10px] uppercase text-[#2CE5B5]">
                                  Active
                                </span>
                              )}
                            </td>
                            <td className="px-3.5 py-2.5 text-right">
                              {!k.revoked_at && (
                                <button
                                  type="button"
                                  onClick={() => void handleRevokeIngestionKey(k.id)}
                                  className="rounded p-1 text-[#687A74] hover:bg-[#240D0F] hover:text-[#FF6B73]"
                                  title="Revoke key"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </section>
        )}

        {/* MCP Integration & Tokens */}
        {activeProject && (
          <section className="space-y-4 rounded-xl border border-[#1A2420] bg-[#0C1210]/95 p-6">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#18221E] pb-3">
              <div className="flex items-center gap-2">
                <Terminal className="h-4 w-4 text-[#2CE5B5]" />
                <h2 className="text-sm font-medium text-[#EEF3F1]">
                  MCP Server Integration ({activeProject.name})
                </h2>
              </div>
              <div className="inline-flex items-center gap-1.5 rounded border border-[#1A4A3C] bg-[#0B231C] px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-[#2CE5B5]">
                <ShieldCheck className="h-3.5 w-3.5" /> Streamable HTTP · Read-Only
              </div>
            </div>

            <div className="rounded-md border border-[#18221E] bg-[#080D0B] px-3.5 py-2.5 text-xs">
              <span className="font-mono text-[10px] uppercase tracking-wider text-[#7D948D]">
                MCP Endpoint:{" "}
              </span>
              <code className="font-mono text-[#7CFFD9]">{mcpUrl}</code>
            </div>

            {canAdmin && (
              <>
                <form onSubmit={handleCreateMcpToken} className="space-y-3">
                  <div className="flex flex-wrap gap-2">
                    <input
                      type="text"
                      required
                      value={newTokenName}
                      onChange={(e) => setNewTokenName(e.target.value)}
                      placeholder="claude-code-local"
                      className="ops-input min-w-52 flex-1 rounded-md px-3 py-2 text-sm"
                    />
                    <button
                      type="submit"
                      disabled={busy}
                      className="rounded-md bg-[#2CE5B5] px-4 py-2 text-xs font-semibold text-[#05130E] hover:bg-[#49F2C6]"
                    >
                      Generate MCP token
                    </button>
                  </div>

                  <div className="grid gap-px overflow-hidden rounded-lg border border-[#18221E] bg-[#18221E] sm:grid-cols-2">
                    {MCP_SCOPES.map((s) => (
                      <label
                        key={s.id}
                        className="flex cursor-pointer items-start gap-2.5 bg-[#090E0C] p-3 text-xs hover:bg-[#101815]"
                      >
                        <input
                          type="checkbox"
                          checked={selectedScopes.includes(s.id)}
                          onChange={() => toggleScope(s.id)}
                          className="mt-0.5 accent-[#2CE5B5]"
                        />
                        <span>
                          <span className="block font-mono font-medium text-[#7CFFD9]">
                            {s.label}
                          </span>
                          <span className="text-[#80948D]">{s.desc}</span>
                        </span>
                      </label>
                    ))}
                  </div>
                </form>

                {createdToken && (
                  <div className="space-y-2 rounded-lg border border-[#1E473B] bg-[#0B201A] p-3.5 text-xs text-[#D5FBF0]">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">
                        Save this MCP bearer token now — it will never be displayed again:
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard.writeText(createdToken.raw_token);
                          notify("success", "Copied MCP bearer token.");
                        }}
                        className="inline-flex items-center gap-1 rounded border border-[#1F4B3E] bg-[#071511] px-2.5 py-1 text-[11px] font-medium text-[#7CFFD9]"
                      >
                        <Copy className="h-3 w-3" /> Copy
                      </button>
                    </div>
                    <code className="block break-all font-mono font-semibold text-[#2CE5B5]">
                      {createdToken.raw_token}
                    </code>
                  </div>
                )}

                {mcpTokens.length > 0 && (
                  <div className="overflow-x-auto rounded-lg border border-[#18221E]">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-[#18221E] bg-[#090E0C] font-mono text-[10px] uppercase tracking-wider text-[#6F827B]">
                        <tr>
                          <th className="px-3.5 py-2.5">Name</th>
                          <th className="px-3.5 py-2.5">Prefix</th>
                          <th className="px-3.5 py-2.5">Scopes</th>
                          <th className="px-3.5 py-2.5">Last Used</th>
                          <th className="px-3.5 py-2.5">Status</th>
                          <th className="px-3.5 py-2.5 text-right">Revoke</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#151F1B]">
                        {mcpTokens.map((t) => (
                          <tr key={t.id} className="hover:bg-[#101815]">
                            <td className="px-3.5 py-2.5 font-medium text-[#EEF3F1]">{t.name}</td>
                            <td className="px-3.5 py-2.5 font-mono text-[#8EA19A]">
                              {t.token_prefix}…
                            </td>
                            <td className="px-3.5 py-2.5">
                              <div className="flex flex-wrap gap-1">
                                {t.scopes.map((sc) => (
                                  <span
                                    key={sc}
                                    className="rounded border border-[#22302B] bg-[#080D0B] px-1.5 py-0.5 font-mono text-[10px] text-[#9BB0A8]"
                                  >
                                    {sc}
                                  </span>
                                ))}
                              </div>
                            </td>
                            <td className="px-3.5 py-2.5 font-mono text-[11px] text-[#6B7E77]">
                              {t.last_used_at ? new Date(t.last_used_at).toLocaleString() : "Never"}
                            </td>
                            <td className="px-3.5 py-2.5">
                              {t.revoked_at ? (
                                <span className="rounded border border-[#5A2024] bg-[#240D0F] px-2 py-0.5 font-mono text-[10px] uppercase text-[#FF6B73]">
                                  Revoked
                                </span>
                              ) : (
                                <span className="rounded border border-[#1A4A3C] bg-[#0B231C] px-2 py-0.5 font-mono text-[10px] uppercase text-[#2CE5B5]">
                                  Active
                                </span>
                              )}
                            </td>
                            <td className="px-3.5 py-2.5 text-right">
                              {!t.revoked_at && (
                                <button
                                  type="button"
                                  onClick={() => void handleRevokeMcpToken(t.id)}
                                  className="rounded p-1 text-[#687A74] hover:bg-[#240D0F] hover:text-[#FF6B73]"
                                  title="Revoke token"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}

            <div className="grid gap-4 border-t border-[#18221E] pt-4 md:grid-cols-2">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-[#8B9D96]">
                    Claude Code CLI
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard.writeText(claudeCliSnippet);
                      notify("success", "Copied Claude Code CLI command.");
                    }}
                    className="inline-flex items-center gap-1 font-mono text-[11px] text-[#2CE5B5] hover:underline"
                  >
                    <Copy className="h-3 w-3" /> Copy
                  </button>
                </div>
                <pre className="overflow-x-auto rounded-lg border border-[#17211D] bg-[#060A08] p-3.5 font-mono text-[11px] text-[#D6E3DE]">
                  {claudeCliSnippet}
                </pre>
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-[#8B9D96]">
                    Project .mcp.json
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard.writeText(mcpJsonSnippet);
                      notify("success", "Copied .mcp.json configuration.");
                    }}
                    className="inline-flex items-center gap-1 font-mono text-[11px] text-[#2CE5B5] hover:underline"
                  >
                    <Copy className="h-3 w-3" /> Copy
                  </button>
                </div>
                <pre className="overflow-x-auto rounded-lg border border-[#17211D] bg-[#060A08] p-3.5 font-mono text-[11px] text-[#D6E3DE]">
                  {mcpJsonSnippet}
                </pre>
              </div>
            </div>
          </section>
        )}
      </div>
    </AppShell>
  );
}
