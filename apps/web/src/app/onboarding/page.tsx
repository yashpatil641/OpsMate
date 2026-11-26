"use client";

import React, { useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, Copy } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useOps } from "@/components/OpsProvider";
import { ApiError, PUBLIC_API_BASE, apiFetch } from "@/lib/api";
import type { IngestionKeyCreated, Organization, Project } from "@/lib/types";

export default function OnboardingPage() {
  const { organizations, projects, activeProject, refreshWorkspace, setActiveProjectId, notify } =
    useOps();

  const [orgName, setOrgName] = useState("");
  const [selectedOrgId, setSelectedOrgId] = useState(organizations[0]?.id || "");
  const [projectName, setProjectName] = useState("");
  const [projectDesc, setProjectDesc] = useState("");
  const [svcName, setSvcName] = useState("payment");
  const [svcHealthUrl, setSvcHealthUrl] = useState("");
  const [createdKey, setCreatedKey] = useState<IngestionKeyCreated | null>(null);
  const [busy, setBusy] = useState(false);

  const effectiveOrgId = selectedOrgId || organizations[0]?.id || "";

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
      notify("success", `Organization "${org.name}" created.`);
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
      notify("success", `Project "${proj.name}" created.`);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to create project.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateService(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProject) return;
    setBusy(true);
    try {
      await apiFetch(`/projects/${activeProject.id}/services`, {
        method: "POST",
        body: JSON.stringify({
          name: svcName,
          health_check_url: svcHealthUrl.trim() || null,
        }),
      });
      setSvcHealthUrl("");
      notify("success", `Service "${svcName}" registered.`);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to register service.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateKey() {
    if (!activeProject) return;
    setBusy(true);
    try {
      const key = await apiFetch<IngestionKeyCreated>(
        `/projects/${activeProject.id}/ingestion-keys`,
        {
          method: "POST",
          body: JSON.stringify({ name: "onboarding-collector" }),
        }
      );
      setCreatedKey(key);
      notify("success", "Ingestion API key generated.");
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to create ingestion key.");
    } finally {
      setBusy(false);
    }
  }

  const curlSnippet = `curl -X POST ${PUBLIC_API_BASE}/api/v1/ingest/logs \\
  -H "Authorization: Bearer ${createdKey ? createdKey.raw_key : "<YOUR_INGESTION_KEY>"}" \\
  -H "Content-Type: application/json" \\
  -d '{
    "service": "${svcName || "payment"}",
    "level": "ERROR",
    "message": "Timeout acquiring database connection from pool",
    "trace_id": "tr_demo_01",
    "attributes": {"route": "/api/checkout", "duration_ms": 5004}
  }'`;

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#2CE5B5]">
              Setup Pipeline
            </span>
            <h1 className="mt-1 text-2xl font-normal tracking-[-0.03em] text-[#EEF3F1]">
              Workspace Onboarding
            </h1>
            <p className="mt-1 text-sm text-[#869992]">
              Connect services, ingest logs, index runbooks, and authorize Claude Code via MCP.
            </p>
          </div>
          {activeProject && (
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 rounded-md bg-[#2CE5B5] px-3.5 py-2 text-xs font-semibold text-[#05130E] hover:bg-[#49F2C6]"
            >
              Go to overview <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          )}
        </div>

        {/* Step 1: Organization */}
        <section className="rounded-xl border border-[#1A2420] bg-[#0C1210]/95 p-5">
          <div className="mb-3 flex items-center gap-2.5">
            <CheckCircle2
              className={`h-4 w-4 ${organizations.length > 0 ? "text-[#2CE5B5]" : "text-[#42554E]"}`}
            />
            <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]">
              Step 01
            </span>
            <h2 className="text-sm font-medium text-[#EEF3F1]">Create Organization</h2>
          </div>
          {organizations.length > 0 && (
            <p className="mb-3 text-xs text-[#8EA19A]">
              Active organizations:{" "}
              <span className="font-medium text-[#7CFFD9]">
                {organizations.map((o) => o.name).join(", ")}
              </span>
            </p>
          )}
          <form onSubmit={handleCreateOrg} className="flex flex-wrap gap-2">
            <input
              type="text"
              required
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              placeholder="Acme Engineering"
              className="ops-input min-w-52 flex-1 rounded-md px-3 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={busy}
              className="rounded-md bg-[#2CE5B5] px-4 py-2 text-xs font-semibold text-[#05130E] hover:bg-[#49F2C6] disabled:opacity-60"
            >
              Create org
            </button>
          </form>
        </section>

        {/* Step 2: Project */}
        <section className="rounded-xl border border-[#1A2420] bg-[#0C1210]/95 p-5">
          <div className="mb-3 flex items-center gap-2.5">
            <CheckCircle2
              className={`h-4 w-4 ${projects.length > 0 ? "text-[#2CE5B5]" : "text-[#42554E]"}`}
            />
            <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]">
              Step 02
            </span>
            <h2 className="text-sm font-medium text-[#EEF3F1]">Create Project</h2>
          </div>
          {organizations.length === 0 ? (
            <p className="text-xs text-[#6F827B]">Create an organization above first.</p>
          ) : (
            <form onSubmit={handleCreateProject} className="grid gap-3 sm:grid-cols-3">
              <select
                value={effectiveOrgId}
                onChange={(e) => setSelectedOrgId(e.target.value)}
                className="ops-input rounded-md px-3 py-2 text-sm"
              >
                {organizations.map((o) => (
                  <option key={o.id} value={o.id} className="bg-[#0C1210]">
                    {o.name}
                  </option>
                ))}
              </select>
              <input
                type="text"
                required
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                placeholder="Checkout Production"
                className="ops-input rounded-md px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={busy}
                className="rounded-md bg-[#2CE5B5] px-4 py-2 text-xs font-semibold text-[#05130E] hover:bg-[#49F2C6] disabled:opacity-60"
              >
                Create project
              </button>
            </form>
          )}
        </section>

        {/* Step 3 & 4 */}
        {activeProject && (
          <section className="space-y-4 rounded-xl border border-[#1A2420] bg-[#0C1210]/95 p-5">
            <div className="flex items-center gap-2.5">
              <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#2CE5B5]">
                Step 03–04
              </span>
              <h2 className="text-sm font-medium text-[#EEF3F1]">
                Register Service & Ingestion Key ({activeProject.name})
              </h2>
            </div>

            <form onSubmit={handleCreateService} className="grid gap-3 sm:grid-cols-3">
              <input
                type="text"
                required
                value={svcName}
                onChange={(e) => setSvcName(e.target.value)}
                placeholder="payment"
                className="ops-input rounded-md px-3 py-2 text-sm"
              />
              <input
                type="url"
                value={svcHealthUrl}
                onChange={(e) => setSvcHealthUrl(e.target.value)}
                placeholder="Optional health URL (https://...)"
                className="ops-input rounded-md px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={busy}
                className="rounded-md border border-[#22302B] bg-[#101815] px-4 py-2 text-xs font-semibold text-[#EEF3F1] hover:border-[#2CE5B5]/40 hover:text-[#7CFFD9]"
              >
                Register service
              </button>
            </form>

            <div className="border-t border-[#18221E] pt-4">
              <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs text-[#9FB2AB]">
                  Send structured logs with a project ingestion API key
                </span>
                <button
                  type="button"
                  onClick={handleCreateKey}
                  disabled={busy}
                  className="rounded-md border border-[#1E473B] bg-[#0B231C] px-3 py-1.5 text-xs font-semibold text-[#2CE5B5] hover:bg-[#103026]"
                >
                  Generate ingestion key
                </button>
              </div>

              {createdKey && (
                <div className="mb-3 rounded-lg border border-[#4D3B16] bg-[#181309] p-3 text-xs text-[#FCE6B0]">
                  <p className="font-medium">Save this ingestion key now — shown once:</p>
                  <code className="mt-1 block break-all font-mono font-semibold text-[#2CE5B5]">
                    {createdKey.raw_key}
                  </code>
                </div>
              )}

              <div className="relative">
                <pre className="overflow-x-auto rounded-lg border border-[#17211D] bg-[#060A08] p-3.5 font-mono text-xs text-[#D6E3DE]">
                  {curlSnippet}
                </pre>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard.writeText(curlSnippet);
                    notify("success", "Copied curl command.");
                  }}
                  className="absolute top-2.5 right-2.5 inline-flex items-center gap-1 rounded border border-[#22302B] bg-[#0C1210] px-2.5 py-1 text-[11px] text-[#B8C7C1] hover:border-[#2CE5B5]/40 hover:text-white"
                >
                  <Copy className="h-3 w-3" /> Copy
                </button>
              </div>
            </div>

            <div className="flex flex-wrap gap-3 border-t border-[#18221E] pt-4 text-xs">
              <Link
                href="/knowledge"
                className="inline-flex items-center gap-1.5 rounded-md border border-[#202D28] bg-[#080D0B] px-3.5 py-2 font-medium text-[#CBD6D2] hover:border-[#2CE5B5]/40 hover:text-[#7CFFD9]"
              >
                05. Upload Runbooks <ArrowRight className="h-3.5 w-3.5 text-[#2CE5B5]" />
              </Link>
              <Link
                href="/settings"
                className="inline-flex items-center gap-1.5 rounded-md border border-[#202D28] bg-[#080D0B] px-3.5 py-2 font-medium text-[#CBD6D2] hover:border-[#2CE5B5]/40 hover:text-[#7CFFD9]"
              >
                06. Connect Claude Code (MCP) <ArrowRight className="h-3.5 w-3.5 text-[#2CE5B5]" />
              </Link>
            </div>
          </section>
        )}
      </div>
    </AppShell>
  );
}
