"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Copy,
  RefreshCw,
  ScrollText,
  Search,
  Terminal,
  Upload,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useOps } from "@/components/OpsProvider";
import { ApiError, PUBLIC_API_BASE, apiFetch } from "@/lib/api";
import type { LogIngestResponse, LogListResponse, LogRecord, Service } from "@/lib/types";

const LEVEL_BADGE: Record<string, string> = {
  ERROR: "border-[#5A2024] bg-[#240D0F] text-[#FF6B73]",
  CRITICAL: "border-[#7A242B] bg-[#2E0E11] text-[#FF8C92]",
  FATAL: "border-[#7A242B] bg-[#2E0E11] text-[#FF8C92]",
  WARN: "border-[#533D14] bg-[#211909] text-[#F5B841]",
  WARNING: "border-[#533D14] bg-[#211909] text-[#F5B841]",
  INFO: "border-[#1A4A3C] bg-[#0B231C] text-[#2CE5B5]",
  DEBUG: "border-[#222E2A] bg-[#111815] text-[#8EA19A]",
};

const TIME_WINDOWS = [
  { label: "Last 1 hour", minutes: 60 },
  { label: "Last 6 hours", minutes: 360 },
  { label: "Last 24 hours", minutes: 1440 },
  { label: "Last 7 days", minutes: 10080 },
  { label: "Last 30 days", minutes: 43200 },
];

const PAGE_SIZE = 25;

export default function LogsPage() {
  const { activeProject, notify } = useOps();
  const [services, setServices] = useState<Service[]>([]);
  const [logs, setLogs] = useState<LogRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);

  const [serviceFilter, setServiceFilter] = useState("");
  const [levelFilter, setLevelFilter] = useState("");
  const [minutes, setMinutes] = useState(10080);
  const [queryInput, setQueryInput] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const [showImport, setShowImport] = useState(false);
  const [showCurl, setShowCurl] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importText, setImportText] = useState("");
  const [importing, setImporting] = useState(false);

  const canAdmin = activeProject?.role === "owner" || activeProject?.role === "admin";

  const loadServices = useCallback(async () => {
    if (!activeProject) return;
    try {
      const data = await apiFetch<Service[]>(`/projects/${activeProject.id}/services`);
      setServices(data);
    } catch {
      // Non-fatal
    }
  }, [activeProject]);

  const loadLogs = useCallback(async () => {
    if (!activeProject) return;
    setLoading(true);
    try {
      const params = new URLSearchParams({
        minutes: String(minutes),
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      if (serviceFilter) params.set("service", serviceFilter);
      if (levelFilter) params.set("level", levelFilter);
      if (appliedQuery) params.set("query", appliedQuery);

      const data = await apiFetch<LogListResponse>(
        `/projects/${activeProject.id}/logs?${params.toString()}`
      );
      setLogs(data.items);
      setTotal(data.total);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to load logs.");
    } finally {
      setLoading(false);
    }
  }, [activeProject, minutes, offset, serviceFilter, levelFilter, appliedQuery, notify]);

  useEffect(() => {
    setOffset(0);
    setExpandedId(null);
    void loadServices();
  }, [activeProject?.id, loadServices]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    setOffset(0);
    setAppliedQuery(queryInput.trim());
  }

  async function handleBulkImport(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProject) return;
    if (!importFile && !importText.trim()) {
      notify("error", "Select a JSON/NDJSON file or paste log JSON events.");
      return;
    }

    setImporting(true);
    try {
      let res: LogIngestResponse;
      if (importFile) {
        const form = new FormData();
        form.append("file", importFile);
        res = await apiFetch<LogIngestResponse>(`/projects/${activeProject.id}/logs/import`, {
          method: "POST",
          body: form,
        });
      } else {
        const trimmed = importText.trim();
        let body: string;
        try {
          JSON.parse(trimmed);
          body = trimmed;
          res = await apiFetch<LogIngestResponse>(`/projects/${activeProject.id}/logs/import`, {
            method: "POST",
            body,
          });
        } catch {
          const form = new FormData();
          form.append("file", new Blob([trimmed], { type: "application/x-ndjson" }), "pasted.ndjson");
          res = await apiFetch<LogIngestResponse>(`/projects/${activeProject.id}/logs/import`, {
            method: "POST",
            body: form,
          });
        }
      }

      notify(
        res.rejected > 0 ? "info" : "success",
        `Imported ${res.accepted} log events (${res.rejected} rejected).`
      );
      setShowImport(false);
      setImportFile(null);
      setImportText("");
      setOffset(0);
      await loadLogs();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Log import failed.");
    } finally {
      setImporting(false);
    }
  }

  const curlSnippet = `curl -X POST ${PUBLIC_API_BASE}/api/v1/ingest/logs \\
  -H "Authorization: Bearer <YOUR_INGESTION_KEY>" \\
  -H "Content-Type: application/json" \\
  -d '{
    "events": [
      {
        "service": "${serviceFilter || services[0]?.slug || "payment"}",
        "level": "ERROR",
        "message": "Timeout acquiring connection from pool",
        "trace_id": "tr_9921a",
        "attributes": {"route": "/api/checkout", "duration_ms": 5003}
      }
    ]
  }'`;

  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#2CE5B5]">
              Structured Telemetry
            </span>
            <h1 className="mt-1 text-2xl font-normal tracking-[-0.03em] text-[#EEF3F1]">
              Logs Explorer
            </h1>
            <p className="mt-1 text-sm text-[#869992]">
              Project-scoped events with secret redaction, trace correlation, and JSON inspection.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => setShowCurl((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#202D28] bg-[#0C1210] px-3.5 py-2 text-xs font-medium text-[#B8C7C1] transition-colors hover:border-[#2CE5B5]/40 hover:text-white"
            >
              <Terminal className="h-3.5 w-3.5 text-[#2CE5B5]" /> HTTP Ingest
            </button>
            {canAdmin && (
              <button
                type="button"
                onClick={() => setShowImport(true)}
                className="inline-flex items-center gap-1.5 rounded-md bg-[#2CE5B5] px-4 py-2 text-xs font-semibold text-[#05130E] transition-colors hover:bg-[#49F2C6]"
              >
                <Upload className="h-3.5 w-3.5" /> Bulk import
              </button>
            )}
          </div>
        </div>

        {showCurl && (
          <div className="space-y-2.5 rounded-xl border border-[#1E473B] bg-[#0C1210] p-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[11px] uppercase tracking-wider text-[#7CFFD9]">
                Project Ingestion Endpoint (Authorization: Bearer ing_...)
              </span>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard.writeText(curlSnippet);
                  notify("success", "Copied ingestion curl command.");
                }}
                className="inline-flex items-center gap-1 rounded-md border border-[#22302B] bg-[#080D0B] px-2.5 py-1 text-[11px] font-medium text-[#B8C7C1] hover:border-[#2CE5B5]/40 hover:text-white"
              >
                <Copy className="h-3 w-3" /> Copy
              </button>
            </div>
            <pre className="overflow-x-auto rounded-lg border border-[#16201C] bg-[#060A08] p-3.5 font-mono text-xs text-[#D6E3DE]">
              {curlSnippet}
            </pre>
          </div>
        )}

        {/* Filter Bar */}
        <form
          onSubmit={handleSearchSubmit}
          className="grid gap-3 rounded-xl border border-[#1A2420] bg-[#0C1210]/95 p-4 sm:grid-cols-12"
        >
          <div className="sm:col-span-3">
            <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]">
              Service
            </label>
            <select
              value={serviceFilter}
              onChange={(e) => {
                setOffset(0);
                setServiceFilter(e.target.value);
              }}
              className="ops-input w-full rounded-md px-3 py-2 text-xs"
            >
              <option value="" className="bg-[#0C1210]">
                All services
              </option>
              {services.map((svc) => (
                <option key={svc.id} value={svc.slug} className="bg-[#0C1210]">
                  {svc.name} ({svc.slug})
                </option>
              ))}
            </select>
          </div>

          <div className="sm:col-span-2">
            <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]">
              Level
            </label>
            <select
              value={levelFilter}
              onChange={(e) => {
                setOffset(0);
                setLevelFilter(e.target.value);
              }}
              className="ops-input w-full rounded-md px-3 py-2 text-xs"
            >
              <option value="" className="bg-[#0C1210]">
                All levels
              </option>
              <option value="ERROR" className="bg-[#0C1210]">
                ERROR
              </option>
              <option value="WARN" className="bg-[#0C1210]">
                WARN
              </option>
              <option value="INFO" className="bg-[#0C1210]">
                INFO
              </option>
              <option value="DEBUG" className="bg-[#0C1210]">
                DEBUG
              </option>
            </select>
          </div>

          <div className="sm:col-span-2">
            <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]">
              Window
            </label>
            <select
              value={minutes}
              onChange={(e) => {
                setOffset(0);
                setMinutes(Number(e.target.value));
              }}
              className="ops-input w-full rounded-md px-3 py-2 text-xs"
            >
              {TIME_WINDOWS.map((w) => (
                <option key={w.minutes} value={w.minutes} className="bg-[#0C1210]">
                  {w.label}
                </option>
              ))}
            </select>
          </div>

          <div className="sm:col-span-5">
            <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]">
              Message / Trace Filter
            </label>
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute top-2.5 left-3 h-3.5 w-3.5 text-[#5D7069]" />
                <input
                  type="text"
                  value={queryInput}
                  onChange={(e) => setQueryInput(e.target.value)}
                  placeholder="pool, timeout, tr_..."
                  className="ops-input w-full rounded-md py-2 pr-3 pl-8 text-xs"
                />
              </div>
              <button
                type="submit"
                className="rounded-md bg-[#2CE5B5] px-3.5 py-2 text-xs font-semibold text-[#05130E] hover:bg-[#49F2C6]"
              >
                Search
              </button>
              <button
                type="button"
                onClick={() => void loadLogs()}
                title="Refresh logs"
                className="rounded-md border border-[#202D28] bg-[#080D0B] px-2.5 py-2 text-[#8FA39C] hover:border-[#2CE5B5]/40 hover:text-white"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              </button>
            </div>
          </div>
        </form>

        {/* Telemetry Table */}
        <div className="overflow-hidden rounded-xl border border-[#1A2420] bg-[#0C1210]/95">
          {loading && logs.length === 0 ? (
            <div className="space-y-2.5 p-6">
              {[0, 1, 2, 3, 4].map((i) => (
                <div key={i} className="h-10 animate-pulse rounded-md bg-[#111A16]" />
              ))}
            </div>
          ) : logs.length === 0 ? (
            <div className="p-12 text-center">
              <ScrollText className="mx-auto h-8 w-8 text-[#364A43]" />
              <p className="mt-3 text-sm font-medium text-[#DCE5E1]">No matching logs found</p>
              <p className="mt-1 text-xs text-[#798D86]">
                Try expanding the time range, clearing filters, or bulk-importing events.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#18221E] bg-[#090E0C] font-mono text-[10px] uppercase tracking-[0.14em] text-[#6F827B]">
                  <tr>
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-3 py-3">Level</th>
                    <th className="px-3 py-3">Service</th>
                    <th className="px-3 py-3">Message</th>
                    <th className="px-3 py-3">Trace ID</th>
                    <th className="px-4 py-3 text-right">Inspect</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#151F1B]">
                  {logs.map((entry) => {
                    const isOpen = expandedId === entry.id;
                    const levelUpper = entry.level.toUpperCase();
                    return (
                      <React.Fragment key={entry.id}>
                        <tr
                          onClick={() => setExpandedId(isOpen ? null : entry.id)}
                          className={`cursor-pointer transition-colors ${
                            isOpen ? "bg-[#101916]" : "hover:bg-[#101815]"
                          }`}
                        >
                          <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px] text-[#778B84]">
                            {new Date(entry.timestamp).toLocaleString()}
                          </td>
                          <td className="whitespace-nowrap px-3 py-3">
                            <span
                              className={`inline-flex rounded border px-1.5 py-0.5 font-mono text-[10px] font-medium uppercase ${
                                LEVEL_BADGE[levelUpper] || LEVEL_BADGE.INFO
                              }`}
                            >
                              {levelUpper}
                            </span>
                          </td>
                          <td className="whitespace-nowrap px-3 py-3 font-mono text-[11px] font-medium text-[#DDE7E3]">
                            {entry.service_name}
                          </td>
                          <td className="max-w-md truncate px-3 py-3 text-[#C5D1CC]">
                            {entry.message}
                          </td>
                          <td className="whitespace-nowrap px-3 py-3 font-mono text-[11px] text-[#6B7E77]">
                            {entry.trace_id || "—"}
                          </td>
                          <td className="px-4 py-3 text-right text-[#6B7E77]">
                            {isOpen ? (
                              <ChevronUp className="inline h-4 w-4 text-[#2CE5B5]" />
                            ) : (
                              <ChevronDown className="inline h-4 w-4" />
                            )}
                          </td>
                        </tr>
                        {isOpen && (
                          <tr className="bg-[#080D0B]">
                            <td colSpan={6} className="border-t border-[#16201C] px-5 py-4">
                              <div className="space-y-3">
                                <div className="flex flex-wrap gap-5 font-mono text-[11px] text-[#7D948D]">
                                  <span>
                                    <strong className="text-[#CBD6D2]">ID</strong> {entry.id}
                                  </span>
                                  <span>
                                    <strong className="text-[#CBD6D2]">SOURCE</strong>{" "}
                                    {entry.source_name}
                                  </span>
                                  <span>
                                    <strong className="text-[#CBD6D2]">INGESTED</strong>{" "}
                                    {new Date(entry.ingested_at).toLocaleString()}
                                  </span>
                                </div>
                                <div className="rounded-lg border border-[#1A2420] bg-[#0C1210] p-3.5">
                                  <p className="mb-1.5 font-mono text-[10px] uppercase tracking-[0.14em] text-[#6F827B]">
                                    Full Message
                                  </p>
                                  <p className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-[#EEF3F1]">
                                    {entry.message}
                                  </p>
                                </div>
                                <div className="rounded-lg border border-[#1A2420] bg-[#060A08] p-3.5">
                                  <p className="mb-1.5 font-mono text-[10px] uppercase tracking-[0.14em] text-[#2CE5B5]">
                                    Attributes
                                  </p>
                                  <pre className="overflow-x-auto font-mono text-[11px] text-[#B8C7C1]">
                                    {JSON.stringify(entry.attributes || {}, null, 2)}
                                  </pre>
                                </div>
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {total > 0 && (
            <div className="flex items-center justify-between border-t border-[#18221E] bg-[#090E0C] px-4 py-3 text-xs text-[#7D948D]">
              <span className="font-mono text-[11px]">
                Showing {offset + 1}–{Math.min(offset + logs.length, total)} of {total}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  className="inline-flex items-center gap-1 rounded-md border border-[#202D28] bg-[#0C1210] px-2.5 py-1 text-xs font-medium text-[#B8C7C1] hover:border-[#2CE5B5]/40 disabled:opacity-35"
                >
                  <ChevronLeft className="h-3.5 w-3.5" /> Prev
                </button>
                <span className="font-mono text-[11px]">
                  {currentPage} / {totalPages}
                </span>
                <button
                  type="button"
                  disabled={offset + PAGE_SIZE >= total}
                  onClick={() => setOffset(offset + PAGE_SIZE)}
                  className="inline-flex items-center gap-1 rounded-md border border-[#202D28] bg-[#0C1210] px-2.5 py-1 text-xs font-medium text-[#B8C7C1] hover:border-[#2CE5B5]/40 disabled:opacity-35"
                >
                  Next <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Bulk Import Modal */}
      {showImport && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
          <form
            onSubmit={handleBulkImport}
            className="w-full max-w-xl space-y-4 rounded-xl border border-[#1E2E28] bg-[#0C1210] p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <div>
                <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#2CE5B5]">
                  JSON / NDJSON
                </span>
                <h2 className="text-base font-medium text-[#EEF3F1]">Bulk Import Logs</h2>
              </div>
              <button
                type="button"
                onClick={() => setShowImport(false)}
                className="rounded p-1 text-[#6B7E77] hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div>
              <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-wider text-[#7D948D]">
                Upload .json or .ndjson file (max 5 MB)
              </label>
              <input
                type="file"
                accept=".json,.ndjson,.jsonl,.txt"
                onChange={(e) => setImportFile(e.target.files?.[0] || null)}
                className="ops-input block w-full rounded-md px-3 py-2 text-xs text-[#C5D1CC] file:mr-3 file:rounded file:border-0 file:bg-[#0B231C] file:px-2.5 file:py-1 file:text-xs file:font-semibold file:text-[#2CE5B5]"
              />
            </div>

            <div>
              <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-wider text-[#7D948D]">
                Or paste JSON array / NDJSON lines
              </label>
              <textarea
                rows={7}
                value={importText}
                onChange={(e) => setImportText(e.target.value)}
                placeholder={`[{"service": "payment", "level": "ERROR", "message": "Timeout acquiring DB connection", "trace_id": "tr_demo_01"}]`}
                className="ops-input w-full rounded-md p-3 font-mono text-xs"
              />
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowImport(false)}
                className="rounded-md border border-[#22302B] px-3.5 py-2 text-xs font-medium text-[#9BB0A8] hover:text-white"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={importing}
                className="rounded-md bg-[#2CE5B5] px-4 py-2 text-xs font-semibold text-[#05130E] hover:bg-[#49F2C6] disabled:opacity-60"
              >
                {importing ? "Importing..." : "Import logs"}
              </button>
            </div>
          </form>
        </div>
      )}
    </AppShell>
  );
}
