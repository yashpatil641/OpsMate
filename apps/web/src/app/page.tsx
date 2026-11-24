"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BookOpen,
  MessageSquareCode,
  RefreshCw,
  ScrollText,
  Server,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useOps } from "@/components/OpsProvider";
import { ApiError, apiFetch } from "@/lib/api";
import type { HealthCheckResult, ProjectOverview, Service } from "@/lib/types";

const STATUS_STYLE: Record<string, string> = {
  healthy: "border-[#1A4A3C] bg-[#0B231C] text-[#2CE5B5]",
  degraded: "border-[#533D14] bg-[#211909] text-[#F5B841]",
  unhealthy: "border-[#5A2024] bg-[#240D0F] text-[#FF6B73]",
  unknown: "border-[#222E2A] bg-[#111815] text-[#8EA19A]",
};

export default function OverviewPage() {
  const { activeProject, notify } = useOps();
  const [overview, setOverview] = useState<ProjectOverview | null>(null);
  const [services, setServices] = useState<Service[]>([]);
  const [loading, setLoading] = useState(false);
  const [checkingId, setCheckingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!activeProject) return;
    setLoading(true);
    setError(null);
    try {
      const [ov, svcs] = await Promise.all([
        apiFetch<ProjectOverview>(`/projects/${activeProject.id}/overview`),
        apiFetch<Service[]>(`/projects/${activeProject.id}/services`),
      ]);
      setOverview(ov);
      setServices(svcs);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load project overview.");
    } finally {
      setLoading(false);
    }
  }, [activeProject]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleQuickCheck(svc: Service) {
    if (!activeProject) return;
    setCheckingId(svc.id);
    try {
      const res = await apiFetch<HealthCheckResult>(
        `/projects/${activeProject.id}/services/${svc.id}/health-check`,
        { method: "POST" }
      );
      notify("info", `${res.service_slug}: ${res.status} — ${res.summary}`);
      await loadData();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Health check failed.");
    } finally {
      setCheckingId(null);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        {error && (
          <div className="rounded-lg border border-[#5A2024] bg-[#210D0F] px-4 py-3 text-xs text-[#FF8C92]">
            {error}
          </div>
        )}

        {overview && !overview.llm_configured && (
          <div className="flex items-start justify-between gap-4 rounded-lg border border-[#4D3B16] bg-[#181309]/90 px-4 py-3 text-xs text-[#E8C984]">
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#F5B841]" />
              <div>
                <p className="font-medium text-[#FCE6B0]">Web AI agent key not configured</p>
                <p className="mt-0.5 text-[#BFA56B]">
                  Provider <code className="font-mono text-[#FCE6B0]">{overview.llm_provider}</code> (
                  <code className="font-mono text-[#FCE6B0]">{overview.llm_model}</code>) requires{" "}
                  <code className="font-mono text-[#FCE6B0]">LLM_API_KEY</code> in{" "}
                  <code className="font-mono text-[#FCE6B0]">.env</code>. MCP tools, logs, health
                  probes, and runbooks remain fully operational.
                </p>
              </div>
            </div>
            <Link
              href="/settings"
              className="shrink-0 font-mono text-[11px] font-medium text-[#2CE5B5] hover:underline"
            >
              MCP setup →
            </Link>
          </div>
        )}

        {/* Architectural Hero + 2x2 Hairline Bento Metrics (inspired by ZeBeyond) */}
        <section className="overflow-hidden rounded-xl border border-[#1A2420] bg-[#0C1210]/95 shadow-2xl">
          <div className="grid lg:grid-cols-12">
            {/* Left Intro Block */}
            <div className="flex flex-col justify-between border-b border-[#1A2420] p-6 lg:col-span-5 lg:border-r lg:border-b-0 lg:p-8">
              <div>
                <div className="inline-flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.16em] text-[#7D948D]">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#2CE5B5]" />
                  Incident Command
                </div>
                <h1 className="mt-3 text-2xl font-normal tracking-[-0.03em] text-[#EEF3F1] sm:text-3xl">
                  Debug production{" "}
                  <span className="text-[#2CE5B5]">with live evidence</span>
                </h1>
                <p className="mt-3 text-sm leading-relaxed text-[#8B9D96]">
                  Correlate structured logs, run SSRF-hardened service probes, and query indexed
                  runbooks across your web console and Claude Code MCP tools.
                </p>
              </div>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link
                  href="/investigations"
                  className="inline-flex items-center gap-2 rounded-md bg-[#2CE5B5] px-4 py-2.5 text-xs font-semibold text-[#05130E] transition-colors hover:bg-[#49F2C6]"
                >
                  <MessageSquareCode className="h-3.5 w-3.5" />
                  Start investigation
                </Link>
                <Link
                  href="/logs"
                  className="inline-flex items-center gap-1.5 rounded-md border border-[#202D28] bg-[#080D0B] px-3.5 py-2.5 text-xs font-medium text-[#B8C7C1] transition-colors hover:border-[#2CE5B5]/40 hover:text-white"
                >
                  Explore logs <ArrowRight className="h-3.5 w-3.5 text-[#2CE5B5]" />
                </Link>
              </div>
            </div>

            {/* Right 2x2 Hairline Bento Grid */}
            <div className="grid grid-cols-1 gap-px bg-[#1A2420] sm:grid-cols-2 lg:col-span-7">
              {loading && !overview ? (
                [0, 1, 2, 3].map((i) => (
                  <div key={i} className="h-44 animate-pulse bg-[#0C1210] p-6" />
                ))
              ) : overview ? (
                <>
                  <div className="flex flex-col justify-between bg-[#0C1210] p-6 transition-colors hover:bg-[#0F1714]">
                    <div className="flex items-center justify-between">
                      <div className="flex h-9 w-9 items-center justify-center rounded-md border border-[#22302B] bg-[#080D0B] text-[#2CE5B5]">
                        <ScrollText className="h-4 w-4" />
                      </div>
                      <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#667872]">
                        24h Window
                      </span>
                    </div>
                    <div className="mt-5">
                      <p className="text-2xl font-normal tracking-tight tabular-nums text-[#F2F6F4]">
                        {overview.logs_last_24h}{" "}
                        <span className="text-base text-[#8EA19A]">events</span>
                      </p>
                      <p className="mt-1 text-xs text-[#80948D]">
                        <span className="font-mono font-medium text-[#FF6B73]">
                          {overview.error_logs_last_24h}
                        </span>{" "}
                        error or critical alerts captured
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-col justify-between bg-[#0C1210] p-6 transition-colors hover:bg-[#0F1714]">
                    <div className="flex items-center justify-between">
                      <div className="flex h-9 w-9 items-center justify-center rounded-md border border-[#22302B] bg-[#080D0B] text-[#2CE5B5]">
                        <Server className="h-4 w-4" />
                      </div>
                      <Link
                        href="/services"
                        className="inline-flex items-center gap-1 font-mono text-[11px] text-[#2CE5B5] hover:underline"
                      >
                        Registry <ArrowRight className="h-3 w-3" />
                      </Link>
                    </div>
                    <div className="mt-5">
                      <p className="text-2xl font-normal tracking-tight tabular-nums text-[#F2F6F4]">
                        {overview.service_count}{" "}
                        <span className="text-base text-[#8EA19A]">services</span>
                      </p>
                      <p className="mt-1 text-xs text-[#80948D]">
                        Allow-listed HTTP endpoints bound to this project
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-col justify-between bg-[#0C1210] p-6 transition-colors hover:bg-[#0F1714]">
                    <div className="flex items-center justify-between">
                      <div className="flex h-9 w-9 items-center justify-center rounded-md border border-[#22302B] bg-[#080D0B] text-[#2CE5B5]">
                        <Activity className="h-4 w-4" />
                      </div>
                      <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#667872]">
                        Health Posture
                      </span>
                    </div>
                    <div className="mt-5">
                      <div className="flex flex-wrap gap-1.5 font-mono text-[11px]">
                        <span className="rounded border border-[#1A4A3C] bg-[#0B231C] px-2 py-0.5 text-[#2CE5B5]">
                          {overview.health_summary.healthy} healthy
                        </span>
                        <span className="rounded border border-[#533D14] bg-[#211909] px-2 py-0.5 text-[#F5B841]">
                          {overview.health_summary.degraded} degraded
                        </span>
                        {overview.health_summary.unhealthy > 0 && (
                          <span className="rounded border border-[#5A2024] bg-[#240D0F] px-2 py-0.5 text-[#FF6B73]">
                            {overview.health_summary.unhealthy} down
                          </span>
                        )}
                      </div>
                      <p className="mt-2 text-xs text-[#80948D]">
                        {overview.health_summary.unknown} unprobed endpoints remaining
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-col justify-between bg-[#0C1210] p-6 transition-colors hover:bg-[#0F1714]">
                    <div className="flex items-center justify-between">
                      <div className="flex h-9 w-9 items-center justify-center rounded-md border border-[#22302B] bg-[#080D0B] text-[#2CE5B5]">
                        <BookOpen className="h-4 w-4" />
                      </div>
                      <Link
                        href="/knowledge"
                        className="inline-flex items-center gap-1 font-mono text-[11px] text-[#2CE5B5] hover:underline"
                      >
                        Runbooks <ArrowRight className="h-3 w-3" />
                      </Link>
                    </div>
                    <div className="mt-5">
                      <p className="text-2xl font-normal tracking-tight tabular-nums text-[#F2F6F4]">
                        {overview.ready_documents_count}
                        <span className="text-base text-[#6E807A]">
                          {" "}
                          / {overview.indexed_documents_count} indexed
                        </span>
                      </p>
                      <p className="mt-1 text-xs text-[#80948D]">
                        pgvector cosine-indexed project documentation
                      </p>
                    </div>
                  </div>
                </>
              ) : null}
            </div>
          </div>
        </section>

        {/* Bottom Architectural Two-Column Split: Live Service Matrix & Recent Investigations */}
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Live Services Quick Matrix */}
          <section className="rounded-xl border border-[#1A2420] bg-[#0C1210]/95 lg:col-span-7">
            <div className="flex items-center justify-between border-b border-[#18221E] px-5 py-3.5">
              <div className="flex items-center gap-2">
                <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#7D948D]">
                  Live Endpoint Status
                </span>
              </div>
              <Link
                href="/services"
                className="inline-flex items-center gap-1 text-xs font-medium text-[#2CE5B5] hover:underline"
              >
                All services <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
            {services.length === 0 ? (
              <div className="p-8 text-center text-xs text-[#7F928B]">
                No services registered in this project yet.
              </div>
            ) : (
              <div className="divide-y divide-[#16201C]">
                {services.map((svc) => (
                  <div
                    key={svc.id}
                    className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 transition-colors hover:bg-[#101815]"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-[#EEF3F1]">{svc.name}</span>
                        <span className="rounded border border-[#1D2A25] bg-[#080D0B] px-1.5 py-0.5 font-mono text-[10px] text-[#80948D]">
                          {svc.slug}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-xs text-[#788C85]">
                        {svc.last_health_summary || svc.health_check_url || "No endpoint configured"}
                      </p>
                    </div>

                    <div className="flex items-center gap-2.5">
                      <span
                        className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${
                          STATUS_STYLE[svc.last_health_status] || STATUS_STYLE.unknown
                        }`}
                      >
                        {svc.last_health_status}
                        {svc.last_health_latency_ms !== null
                          ? ` · ${svc.last_health_latency_ms}ms`
                          : ""}
                      </span>
                      <button
                        type="button"
                        disabled={!svc.health_check_url || checkingId === svc.id}
                        onClick={() => void handleQuickCheck(svc)}
                        title="Run live health check"
                        className="rounded-md border border-[#1F2C27] bg-[#080D0B] p-1.5 text-[#9BB0A8] transition-colors hover:border-[#2CE5B5]/40 hover:text-[#2CE5B5] disabled:opacity-30"
                      >
                        <RefreshCw
                          className={`h-3.5 w-3.5 ${checkingId === svc.id ? "animate-spin" : ""}`}
                        />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Recent Investigations */}
          <section className="rounded-xl border border-[#1A2420] bg-[#0C1210]/95 lg:col-span-5">
            <div className="flex items-center justify-between border-b border-[#18221E] px-5 py-3.5">
              <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#7D948D]">
                Recent Investigations
              </span>
              <Link
                href="/investigations"
                className="inline-flex items-center gap-1 text-xs font-medium text-[#2CE5B5] hover:underline"
              >
                Open console <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            {!overview || overview.recent_conversations.length === 0 ? (
              <div className="px-5 py-10 text-center">
                <p className="text-sm font-medium text-[#DCE5E1]">No investigations yet</p>
                <p className="mt-1 text-xs text-[#7B8F88]">
                  Ask OpsMate to trace checkout errors, pool exhaustion, or runbook steps.
                </p>
                <Link
                  href="/investigations"
                  className="mt-4 inline-flex items-center gap-1.5 rounded-md bg-[#2CE5B5] px-3.5 py-2 text-xs font-semibold text-[#05130E] hover:bg-[#49F2C6]"
                >
                  Launch first investigation <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            ) : (
              <ul className="divide-y divide-[#16201C]">
                {overview.recent_conversations.map((conv) => (
                  <li key={conv.id}>
                    <Link
                      href={`/investigations?id=${conv.id}`}
                      className="group flex items-center justify-between gap-3 px-5 py-3.5 transition-colors hover:bg-[#101815]"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-[#E4ECE9] group-hover:text-[#7CFFD9]">
                          {conv.title}
                        </p>
                        <p className="mt-0.5 font-mono text-[11px] text-[#667872]">
                          {new Date(conv.updated_at).toLocaleString()}
                        </p>
                      </div>
                      <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[#596D66] transition-transform group-hover:translate-x-0.5 group-hover:text-[#2CE5B5]" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </AppShell>
  );
}
