"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, ArrowRight, Pencil, Plus, RefreshCw, Search, Trash2, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useOps } from "@/components/OpsProvider";
import { ApiError, apiFetch } from "@/lib/api";
import type { HealthCheckResult, Service } from "@/lib/types";

const STATUS_BADGE: Record<string, string> = {
  healthy: "border-[#1A4A3C] bg-[#0B231C] text-[#2CE5B5]",
  degraded: "border-[#533D14] bg-[#211909] text-[#F5B841]",
  unhealthy: "border-[#5A2024] bg-[#240D0F] text-[#FF6B73]",
  unknown: "border-[#222E2A] bg-[#111815] text-[#8EA19A]",
};

const STATUS_FILTERS = ["all", "healthy", "degraded", "unhealthy", "unknown"] as const;

export default function ServicesPage() {
  const { activeProject, notify } = useOps();
  const [services, setServices] = useState<Service[]>([]);
  const [loading, setLoading] = useState(false);
  const [checkingId, setCheckingId] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Service | null>(null);

  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [searchText, setSearchText] = useState("");

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [healthUrl, setHealthUrl] = useState("");
  const [saving, setSaving] = useState(false);

  const canAdmin = activeProject?.role === "owner" || activeProject?.role === "admin";

  const loadServices = useCallback(async () => {
    if (!activeProject) return;
    setLoading(true);
    try {
      const data = await apiFetch<Service[]>(`/projects/${activeProject.id}/services`);
      setServices(data);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to load services.");
    } finally {
      setLoading(false);
    }
  }, [activeProject, notify]);

  useEffect(() => {
    void loadServices();
  }, [loadServices]);

  const filteredServices = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    return services.filter((s) => {
      if (statusFilter !== "all" && s.last_health_status !== statusFilter) return false;
      if (q && !`${s.name} ${s.slug} ${s.description || ""}`.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [services, statusFilter, searchText]);

  function openAdd() {
    setEditing(null);
    setName("");
    setDescription("");
    setHealthUrl("");
    setShowForm(true);
  }

  function openEdit(svc: Service) {
    setEditing(svc);
    setName(svc.name);
    setDescription(svc.description || "");
    setHealthUrl(svc.health_check_url || "");
    setShowForm(true);
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProject) return;
    setSaving(true);
    try {
      if (editing) {
        await apiFetch(`/projects/${activeProject.id}/services/${editing.id}`, {
          method: "PATCH",
          body: JSON.stringify({
            name,
            description: description || null,
            health_check_url: healthUrl.trim(),
          }),
        });
        notify("success", `Updated service "${name}".`);
      } else {
        await apiFetch(`/projects/${activeProject.id}/services`, {
          method: "POST",
          body: JSON.stringify({
            name,
            description: description || null,
            health_check_url: healthUrl.trim() || null,
          }),
        });
        notify("success", `Registered service "${name}".`);
      }
      setShowForm(false);
      await loadServices();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to save service.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(svc: Service) {
    if (!activeProject) return;
    try {
      await apiFetch(`/projects/${activeProject.id}/services/${svc.id}`, {
        method: "DELETE",
      });
      notify("success", `Deleted "${svc.name}".`);
      await loadServices();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to delete service.");
    }
  }

  async function handleCheckNow(svc: Service) {
    if (!activeProject) return;
    setCheckingId(svc.id);
    try {
      const res = await apiFetch<HealthCheckResult>(
        `/projects/${activeProject.id}/services/${svc.id}/health-check`,
        { method: "POST" }
      );
      notify("info", `${res.service_slug}: ${res.status} (${res.summary})`);
      await loadServices();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Health check failed.");
    } finally {
      setCheckingId(null);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        {/* Header */}
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#2CE5B5]">
              Allow-Listed Registry
            </span>
            <h1 className="mt-1 text-2xl font-normal tracking-[-0.03em] text-[#EEF3F1]">
              Registered Services
            </h1>
            <p className="mt-1 text-sm text-[#869992]">
              SSRF-hardened health endpoints and telemetry targets exposed to OpsMate and MCP.
            </p>
          </div>
          {canAdmin && (
            <button
              type="button"
              onClick={openAdd}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#2CE5B5] px-4 py-2 text-xs font-semibold text-[#05130E] transition-colors hover:bg-[#49F2C6]"
            >
              <Plus className="h-3.5 w-3.5" /> Register service
            </button>
          )}
        </div>

        {/* Add/Edit Panel */}
        {showForm && (
          <form
            onSubmit={handleSave}
            className="space-y-4 rounded-xl border border-[#1E473B] bg-[#0C1210] p-5 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-medium text-[#EEF3F1]">
                {editing ? `Edit ${editing.name}` : "Register New Service"}
              </h2>
              <button
                type="button"
                onClick={() => setShowForm(false)}
                className="rounded p-1 text-[#6B7E77] hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-wider text-[#7D948D]">
                  Name
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="payment"
                  className="ops-input w-full rounded-md px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-wider text-[#7D948D]">
                  Health Check URL (HTTP/HTTPS)
                </label>
                <input
                  type="url"
                  value={healthUrl}
                  onChange={(e) => setHealthUrl(e.target.value)}
                  placeholder="https://api.example.com/health"
                  className="ops-input w-full rounded-md px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-wider text-[#7D948D]">
                  Description
                </label>
                <input
                  type="text"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Handles checkout charges"
                  className="ops-input w-full rounded-md px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowForm(false)}
                className="rounded-md border border-[#22302B] px-3.5 py-2 text-xs font-medium text-[#9BB0A8] hover:text-white"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-md bg-[#2CE5B5] px-4 py-2 text-xs font-semibold text-[#05130E] hover:bg-[#49F2C6]"
              >
                {saving ? "Saving..." : "Save service"}
              </button>
            </div>
          </form>
        )}

        {/* Filter Sidebar + Architectural Grid (inspired by ZeBeyond Case Studies) */}
        <div className="grid gap-6 lg:grid-cols-12">
          <aside className="space-y-4 rounded-xl border border-[#1A2420] bg-[#0C1210]/95 p-4 lg:col-span-3 lg:self-start">
            <div>
              <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]">
                Search
              </label>
              <div className="relative">
                <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[#5D7069]" />
                <input
                  type="text"
                  value={searchText}
                  onChange={(e) => setSearchText(e.target.value)}
                  placeholder="Filter slug or name..."
                  className="ops-input w-full rounded-md py-2 pr-3 pl-8 text-xs"
                />
              </div>
            </div>

            <div>
              <p className="mb-2 font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]">
                Choose status:
              </p>
              <div className="space-y-1">
                {STATUS_FILTERS.map((st) => {
                  const active = statusFilter === st;
                  const count =
                    st === "all"
                      ? services.length
                      : services.filter((s) => s.last_health_status === st).length;
                  return (
                    <button
                      key={st}
                      type="button"
                      onClick={() => setStatusFilter(st)}
                      className={`flex w-full items-center justify-between rounded-md px-2.5 py-1.5 text-xs capitalize transition-colors ${
                        active
                          ? "border border-[#1E473B] bg-[#0D211B] text-[#7CFFD9]"
                          : "border border-transparent text-[#8EA19A] hover:bg-[#101815] hover:text-white"
                      }`}
                    >
                      <span className="flex items-center gap-2">
                        <span
                          className={`h-2 w-2 rounded-xs border ${
                            active
                              ? "border-[#2CE5B5] bg-[#2CE5B5]"
                              : "border-[#32453E] bg-transparent"
                          }`}
                        />
                        {st}
                      </span>
                      <span className="font-mono text-[10px] text-[#667872]">{count}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          </aside>

          <div className="lg:col-span-9">
            {loading && services.length === 0 ? (
              <div className="grid gap-px overflow-hidden rounded-xl border border-[#1A2420] bg-[#1A2420] sm:grid-cols-2">
                {[0, 1, 2, 3].map((i) => (
                  <div key={i} className="h-44 animate-pulse bg-[#0C1210] p-5" />
                ))}
              </div>
            ) : filteredServices.length === 0 ? (
              <div className="rounded-xl border border-[#1A2420] bg-[#0C1210] p-12 text-center">
                <Activity className="mx-auto h-8 w-8 text-[#364A43]" />
                <p className="mt-3 text-sm font-medium text-[#DCE5E1]">No matching services</p>
                <p className="mt-1 text-xs text-[#798D86]">
                  Register your application services so OpsMate can map ingested logs and run safe
                  health checks.
                </p>
              </div>
            ) : (
              <div className="grid gap-px overflow-hidden rounded-xl border border-[#1A2420] bg-[#1A2420] sm:grid-cols-2">
                {filteredServices.map((svc) => (
                  <article
                    key={svc.id}
                    className="flex flex-col justify-between bg-[#0C1210] p-5 transition-colors hover:bg-[#101815]"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider">
                          <span className="rounded border border-[#22302B] bg-[#080D0B] px-2 py-0.5 text-[#90A39C]">
                            {svc.slug}
                          </span>
                          <span
                            className={`rounded border px-2 py-0.5 ${
                              STATUS_BADGE[svc.last_health_status] || STATUS_BADGE.unknown
                            }`}
                          >
                            {svc.last_health_status}
                            {svc.last_health_latency_ms !== null
                              ? ` · ${svc.last_health_latency_ms}ms`
                              : ""}
                          </span>
                        </div>
                        {canAdmin && (
                          <div className="flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => openEdit(svc)}
                              title="Edit service"
                              className="rounded p-1 text-[#687A74] hover:bg-[#15201C] hover:text-white"
                            >
                              <Pencil className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDelete(svc)}
                              title="Delete service"
                              className="rounded p-1 text-[#687A74] hover:bg-[#240D0F] hover:text-[#FF6B73]"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        )}
                      </div>

                      <h2 className="mt-3 text-base font-medium tracking-tight text-[#F0F5F3]">
                        {svc.name}
                      </h2>
                      {svc.description && (
                        <p className="mt-1 text-xs text-[#869992]">{svc.description}</p>
                      )}

                      <div className="mt-3 rounded-md border border-[#17211D] bg-[#080D0B] px-3 py-2 font-mono text-[11px] text-[#8DA099]">
                        <div className="truncate">
                          {svc.health_check_url || "No health URL configured"}
                        </div>
                        {svc.last_health_summary && (
                          <div className="mt-1 font-sans text-[11px] text-[#B7C7C1]">
                            {svc.last_health_summary}
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="mt-4 flex items-center justify-between border-t border-[#16201C] pt-3">
                      <span className="font-mono text-[10px] text-[#60736C]">
                        {svc.last_health_checked_at
                          ? `Checked ${new Date(svc.last_health_checked_at).toLocaleTimeString()}`
                          : "Never checked"}
                      </span>
                      <button
                        type="button"
                        disabled={checkingId === svc.id || !svc.health_check_url}
                        onClick={() => void handleCheckNow(svc)}
                        className="inline-flex items-center gap-1.5 text-xs font-medium text-[#2CE5B5] hover:text-[#7CFFD9] disabled:opacity-35"
                      >
                        {checkingId === svc.id ? (
                          <>
                            <RefreshCw className="h-3 w-3 animate-spin" /> Probing...
                          </>
                        ) : (
                          <>
                            Run health check <ArrowRight className="h-3.5 w-3.5" />
                          </>
                        )}
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
