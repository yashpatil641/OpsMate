"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BookOpen, FileText, RefreshCw, Trash2, Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useOps } from "@/components/OpsProvider";
import { ApiError, apiFetch } from "@/lib/api";
import type { DocumentItem } from "@/lib/types";

const STATUS_BADGE: Record<string, string> = {
  ready: "border-[#1A4A3C] bg-[#0B231C] text-[#2CE5B5]",
  processing: "border-[#533D14] bg-[#211909] text-[#F5B841]",
  pending: "border-[#222E2A] bg-[#111815] text-[#8EA19A]",
  failed: "border-[#5A2024] bg-[#240D0F] text-[#FF6B73]",
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function KnowledgePage() {
  const { activeProject, notify } = useOps();
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  const canAdmin = activeProject?.role === "owner" || activeProject?.role === "admin";

  const loadDocuments = useCallback(async () => {
    if (!activeProject) return;
    setLoading(true);
    try {
      const data = await apiFetch<DocumentItem[]>(`/projects/${activeProject.id}/documents`);
      setDocuments(data);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to load documents.");
    } finally {
      setLoading(false);
    }
  }, [activeProject, notify]);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProject || !selectedFile) return;
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", selectedFile);
      const created = await apiFetch<DocumentItem>(`/projects/${activeProject.id}/documents`, {
        method: "POST",
        body: form,
      });
      setSelectedFile(null);
      const input = document.getElementById("runbook-file-input") as HTMLInputElement | null;
      if (input) input.value = "";
      notify(
        created.status === "ready" ? "success" : "info",
        `Uploaded "${created.filename}" (${created.status}, ${created.chunk_count} chunks).`
      );
      await loadDocuments();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(doc: DocumentItem) {
    if (!activeProject) return;
    try {
      await apiFetch(`/projects/${activeProject.id}/documents/${doc.id}`, {
        method: "DELETE",
      });
      notify("success", `Deleted "${doc.filename}".`);
      await loadDocuments();
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to delete document.");
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#2CE5B5]">
              pgvector Runbook RAG
            </span>
            <h1 className="mt-1 text-2xl font-normal tracking-[-0.03em] text-[#EEF3F1]">
              Knowledge & Runbooks
            </h1>
            <p className="mt-1 text-sm text-[#869992]">
              Upload `.pdf`, `.md`, or `.txt` runbooks for semantic retrieval in investigations and
              MCP tools.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadDocuments()}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#202D28] bg-[#0C1210] px-3.5 py-2 text-xs font-medium text-[#B8C7C1] transition-colors hover:border-[#2CE5B5]/40 hover:text-white"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </button>
        </div>

        {canAdmin && (
          <form
            onSubmit={handleUpload}
            className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-dashed border-[#243630] bg-[#0C1210]/90 p-5 transition-colors hover:border-[#2CE5B5]/50"
          >
            <div className="min-w-64 flex-1">
              <label
                htmlFor="runbook-file-input"
                className="mb-2 block font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]"
              >
                Upload & Index Document (.pdf, .md, .txt · max 10 MB)
              </label>
              <input
                id="runbook-file-input"
                type="file"
                accept=".pdf,.md,.markdown,.txt"
                onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                className="ops-input block w-full rounded-md px-3 py-2 text-xs text-[#C5D1CC] file:mr-3 file:rounded file:border-0 file:bg-[#0B231C] file:px-2.5 file:py-1 file:text-xs file:font-semibold file:text-[#2CE5B5]"
              />
            </div>
            <button
              type="submit"
              disabled={uploading || !selectedFile}
              className="mt-4 inline-flex items-center gap-1.5 rounded-md bg-[#2CE5B5] px-4 py-2.5 text-xs font-semibold text-[#05130E] transition-colors hover:bg-[#49F2C6] disabled:opacity-40 sm:mt-5"
            >
              <Upload className="h-3.5 w-3.5" />
              {uploading ? "Indexing..." : "Upload & index"}
            </button>
          </form>
        )}

        <div className="overflow-hidden rounded-xl border border-[#1A2420] bg-[#0C1210]/95">
          {loading && documents.length === 0 ? (
            <div className="space-y-3 p-6">
              {[0, 1, 2].map((i) => (
                <div key={i} className="h-12 animate-pulse rounded-md bg-[#111A16]" />
              ))}
            </div>
          ) : documents.length === 0 ? (
            <div className="p-12 text-center">
              <BookOpen className="mx-auto h-8 w-8 text-[#364A43]" />
              <p className="mt-3 text-sm font-medium text-[#DCE5E1]">No documents indexed yet</p>
              <p className="mt-1 text-xs text-[#798D86]">
                Upload markdown, text, or PDF runbooks so OpsMate and Claude Code can cite recovery
                steps.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#18221E] bg-[#090E0C] font-mono text-[10px] uppercase tracking-[0.14em] text-[#6F827B]">
                  <tr>
                    <th className="px-4 py-3">Document</th>
                    <th className="px-4 py-3">Size</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Chunks</th>
                    <th className="px-4 py-3">Updated</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#151F1B]">
                  {documents.map((doc) => (
                    <tr key={doc.id} className="transition-colors hover:bg-[#101815]">
                      <td className="px-4 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[#22302B] bg-[#080D0B] text-[#2CE5B5]">
                            <FileText className="h-4 w-4" />
                          </div>
                          <div>
                            <div className="text-sm font-medium text-[#EEF3F1]">{doc.filename}</div>
                            <div className="font-mono text-[11px] text-[#6B7E77]">
                              {doc.content_type}
                            </div>
                            {doc.error_message && (
                              <div className="mt-1 text-xs text-[#FF8C92]">{doc.error_message}</div>
                            )}
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3.5 font-mono text-[11px] text-[#95A8A1]">
                        {formatBytes(doc.file_size_bytes)}
                      </td>
                      <td className="px-4 py-3.5">
                        <span
                          className={`inline-flex rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${
                            STATUS_BADGE[doc.status] || STATUS_BADGE.pending
                          }`}
                        >
                          {doc.status}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 font-mono text-xs text-[#DDE7E3]">
                        {doc.chunk_count}
                      </td>
                      <td className="px-4 py-3.5 font-mono text-[11px] text-[#6B7E77]">
                        {new Date(doc.updated_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-3.5 text-right">
                        {canAdmin && (
                          <button
                            type="button"
                            onClick={() => void handleDelete(doc)}
                            title="Delete document and vector chunks"
                            className="rounded p-1.5 text-[#687A74] hover:bg-[#240D0F] hover:text-[#FF6B73]"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
