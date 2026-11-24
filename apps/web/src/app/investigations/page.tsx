"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  ArrowRight,
  ChevronDown,
  ChevronRight,
  Copy,
  FileText,
  Plus,
  ScrollText,
  Send,
  Trash2,
  Wrench,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { MarkdownText } from "@/components/MarkdownText";
import { useOps } from "@/components/OpsProvider";
import { ApiError, apiFetch } from "@/lib/api";
import type {
  Conversation,
  ConversationDetail,
  EvidenceItem,
  SendMessageResponse,
  ToolExecutionSummary,
} from "@/lib/types";

const STARTER_PROMPTS = [
  {
    tag: "ERROR CORRELATION",
    text: "Why is the payment service returning intermittent 500 errors?",
  },
  {
    tag: "RUNBOOK RAG",
    text: "Find the runbook for connection-pool exhaustion and tell me whether current logs match it.",
  },
  {
    tag: "LIVE PROBE",
    text: "Check the health of all services and summarize any recent warnings or errors.",
  },
];

function InvestigationsContent() {
  const { activeProject, notify } = useOps();
  const searchParams = useSearchParams();
  const initialId = searchParams.get("id");

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(initialId);
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [loadingList, setLoadingList] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [sending, setSending] = useState(false);
  const [input, setInput] = useState("");
  const [chatError, setChatError] = useState<string | null>(null);

  const [expandedTimelines, setExpandedTimelines] = useState<Record<string, boolean>>({});
  const [expandedEvidence, setExpandedEvidence] = useState<Record<string, boolean>>({});

  const loadConversations = useCallback(async () => {
    if (!activeProject) return;
    setLoadingList(true);
    try {
      const list = await apiFetch<Conversation[]>(
        `/projects/${activeProject.id}/conversations`
      );
      setConversations(list);
      if (initialId && list.some((c) => c.id === initialId)) {
        setSelectedId(initialId);
      } else if (list.length > 0 && !selectedId) {
        setSelectedId(list[0].id);
      } else if (list.length === 0) {
        setSelectedId(null);
        setDetail(null);
      }
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to load conversations.");
    } finally {
      setLoadingList(false);
    }
  }, [activeProject, initialId, notify, selectedId]);

  useEffect(() => {
    setSelectedId(initialId);
    setDetail(null);
    setChatError(null);
  }, [activeProject?.id, initialId]);

  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    if (!activeProject || !selectedId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setLoadingDetail(true);
    setChatError(null);
    apiFetch<ConversationDetail>(
      `/projects/${activeProject.id}/conversations/${selectedId}`
    )
      .then((d) => {
        if (!cancelled) setDetail(d);
      })
      .catch((err) => {
        if (!cancelled) {
          setChatError(
            err instanceof ApiError ? err.detail : "Failed to load conversation history."
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingDetail(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeProject, selectedId]);

  async function handleNewConversation() {
    if (!activeProject) return;
    try {
      const created = await apiFetch<Conversation>(
        `/projects/${activeProject.id}/conversations`,
        {
          method: "POST",
          body: JSON.stringify({ title: "New investigation" }),
        }
      );
      setConversations((prev) => [created, ...prev]);
      setSelectedId(created.id);
      setChatError(null);
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to create conversation.");
    }
  }

  async function handleDeleteConversation(id: string) {
    if (!activeProject) return;
    try {
      await apiFetch(`/projects/${activeProject.id}/conversations/${id}`, {
        method: "DELETE",
      });
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (selectedId === id) {
        setSelectedId(null);
        setDetail(null);
      }
      notify("success", "Conversation deleted.");
    } catch (err) {
      notify("error", err instanceof ApiError ? err.detail : "Failed to delete conversation.");
    }
  }

  async function handleSend(promptText?: string) {
    if (!activeProject) return;
    const text = (promptText ?? input).trim();
    if (!text || sending) return;

    setChatError(null);
    setSending(true);
    let convId = selectedId;

    try {
      if (!convId) {
        const created = await apiFetch<Conversation>(
          `/projects/${activeProject.id}/conversations`,
          {
            method: "POST",
            body: JSON.stringify({ title: text.slice(0, 120) }),
          }
        );
        convId = created.id;
        setConversations((prev) => [created, ...prev]);
        setSelectedId(created.id);
      }

      const resp = await apiFetch<SendMessageResponse>(
        `/projects/${activeProject.id}/conversations/${convId}/messages`,
        {
          method: "POST",
          body: JSON.stringify({ content: text }),
        }
      );

      if (!promptText) setInput("");

      setDetail((prev) => {
        const existingMsgs = prev && prev.id === convId ? prev.messages : [];
        const existingExecs = prev && prev.id === convId ? prev.tool_executions : [];
        return {
          id: convId!,
          project_id: activeProject.id,
          user_id: prev?.user_id || "",
          title:
            prev?.title && prev.title !== "New investigation"
              ? prev.title
              : text.slice(0, 120),
          created_at: prev?.created_at || resp.user_message.created_at,
          updated_at: resp.assistant_message.created_at,
          messages: [...existingMsgs, resp.user_message, resp.assistant_message],
          tool_executions: [...existingExecs, ...resp.tool_executions],
        };
      });

      setExpandedTimelines((prev) => ({
        ...prev,
        [resp.assistant_message.id]: true,
      }));
      void loadConversations();
    } catch (err) {
      setChatError(err instanceof ApiError ? err.detail : "Investigation request failed.");
    } finally {
      setSending(false);
    }
  }

  function toolsForMessage(toolIds?: string[]): ToolExecutionSummary[] {
    if (!detail || !toolIds || toolIds.length === 0) return [];
    const idSet = new Set(toolIds);
    return detail.tool_executions.filter((t) => idSet.has(t.id));
  }

  return (
    <div className="mx-auto flex h-[calc(100vh-8rem)] max-w-7xl flex-col gap-4 lg:flex-row">
      {/* Threads Rail */}
      <aside className="flex w-full shrink-0 flex-col rounded-xl border border-[#1A2420] bg-[#0C1210]/95 lg:w-72">
        <div className="flex items-center justify-between border-b border-[#18221E] px-4 py-3">
          <h2 className="font-mono text-[10px] font-medium uppercase tracking-[0.16em] text-[#7D948D]">
            Threads
          </h2>
          <button
            type="button"
            onClick={handleNewConversation}
            className="inline-flex items-center gap-1 rounded-md bg-[#2CE5B5] px-2.5 py-1 text-[11px] font-semibold text-[#05130E] transition-colors hover:bg-[#49F2C6]"
          >
            <Plus className="h-3.5 w-3.5" /> New
          </button>
        </div>

        <div className="flex-1 space-y-1 overflow-y-auto p-2.5">
          {loadingList && conversations.length === 0 ? (
            <div className="space-y-2 p-2">
              {[0, 1, 2].map((i) => (
                <div key={i} className="h-12 animate-pulse rounded-md bg-[#111A16]" />
              ))}
            </div>
          ) : conversations.length === 0 ? (
            <p className="p-3 text-xs text-[#6B7E77]">
              No threads yet. Ask a diagnostic question to open an investigation.
            </p>
          ) : (
            conversations.map((c) => {
              const active = selectedId === c.id;
              return (
                <div
                  key={c.id}
                  className={`group flex items-start justify-between gap-2 rounded-md border px-3 py-2.5 transition-colors ${
                    active
                      ? "border-[#1F4B3E] bg-[#0D211B] text-[#7CFFD9]"
                      : "border-transparent text-[#9FB2AB] hover:border-[#1B2722] hover:bg-[#101815] hover:text-[#EEF3F1]"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setSelectedId(c.id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <p className="truncate text-xs font-medium">{c.title}</p>
                    <p className="mt-0.5 font-mono text-[10px] text-[#60736C]">
                      {new Date(c.updated_at).toLocaleString()}
                    </p>
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteConversation(c.id)}
                    title="Delete thread"
                    className="mt-0.5 rounded p-1 text-[#5B6E67] opacity-0 transition-opacity hover:text-[#FF6B73] group-hover:opacity-100"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              );
            })
          )}
        </div>
      </aside>

      {/* Investigation Stream */}
      <section className="flex min-w-0 flex-1 flex-col rounded-xl border border-[#1A2420] bg-[#0C1210]/95">
        <div className="flex-1 space-y-5 overflow-y-auto p-5 lg:p-6">
          {loadingDetail ? (
            <div className="space-y-4">
              <div className="h-12 w-2/3 animate-pulse rounded-lg bg-[#111A16]" />
              <div className="h-36 w-full animate-pulse rounded-lg bg-[#111A16]" />
            </div>
          ) : !detail || detail.messages.length === 0 ? (
            <div className="mx-auto max-w-2xl py-8">
              <div className="text-center">
                <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#2CE5B5]">
                  Bounded Read-Only Reasoning
                </span>
                <h1 className="mt-2 text-2xl font-normal tracking-[-0.03em] text-[#EEF3F1]">
                  Investigate <span className="text-[#2CE5B5]">{activeProject?.name || "project"}</span>
                </h1>
                <p className="mx-auto mt-2 max-w-lg text-sm text-[#869992]">
                  OpsMate inspects allow-listed service endpoints, correlates structured logs, and
                  retrieves pgvector runbook passages with inline citations.
                </p>
              </div>

              <div className="mt-8 grid gap-px overflow-hidden rounded-xl border border-[#1A2420] bg-[#1A2420]">
                {STARTER_PROMPTS.map((item) => (
                  <button
                    key={item.text}
                    type="button"
                    onClick={() => void handleSend(item.text)}
                    disabled={sending}
                    className="group flex items-center justify-between gap-4 bg-[#0B110F] px-5 py-4 text-left transition-colors hover:bg-[#101815]"
                  >
                    <div>
                      <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#2CE5B5]">
                        {item.tag}
                      </span>
                      <p className="mt-1 text-xs font-medium text-[#DCE5E1] group-hover:text-white">
                        {item.text}
                      </p>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-[#4C5E58] transition-transform group-hover:translate-x-0.5 group-hover:text-[#2CE5B5]" />
                  </button>
                ))}
              </div>
            </div>
          ) : (
            detail.messages.map((msg) => {
              if (msg.role === "user") {
                return (
                  <div key={msg.id} className="flex justify-end">
                    <div className="max-w-2xl rounded-lg border border-[#1E473B] bg-[#0D211B] px-4 py-3 text-sm text-[#E9F5F0]">
                      {msg.content}
                    </div>
                  </div>
                );
              }

              const msgTools = toolsForMessage(msg.metadata?.tool_execution_ids);
              const evidence: EvidenceItem[] = msg.metadata?.evidence || [];
              const timelineOpen = !!expandedTimelines[msg.id];
              const evidenceOpen = !!expandedEvidence[msg.id];

              return (
                <div
                  key={msg.id}
                  className="space-y-4 rounded-xl border border-[#1A2521] bg-[#080D0B]/90 p-5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#16201C] pb-3">
                    <div className="flex items-center gap-2.5">
                      <span className="rounded border border-[#1A4A3C] bg-[#0B231C] px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-[#2CE5B5]">
                        OpsMate Agent
                      </span>
                      <span className="font-mono text-[11px] text-[#697C75]">
                        {msgTools.length} tool call{msgTools.length === 1 ? "" : "s"} ·{" "}
                        {evidence.length} evidence item{evidence.length === 1 ? "" : "s"}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        navigator.clipboard.writeText(msg.content);
                        notify("success", "Copied investigation findings.");
                      }}
                      className="inline-flex items-center gap-1 rounded-md border border-[#1E2A25] bg-[#0C1210] px-2.5 py-1 text-[11px] font-medium text-[#9BB0A8] hover:border-[#2CE5B5]/40 hover:text-white"
                    >
                      <Copy className="h-3 w-3" /> Copy
                    </button>
                  </div>

                  <MarkdownText content={msg.content} />

                  {/* Expandable Connected Tool Execution Timeline */}
                  {msgTools.length > 0 && (
                    <div className="overflow-hidden rounded-lg border border-[#1A2420] bg-[#0C1210]">
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedTimelines((prev) => ({
                            ...prev,
                            [msg.id]: !timelineOpen,
                          }))
                        }
                        className="flex w-full items-center justify-between px-4 py-2.5 text-left text-xs font-medium text-[#CBD6D2] hover:bg-[#101815]"
                      >
                        <span className="flex items-center gap-2">
                          <Wrench className="h-3.5 w-3.5 text-[#2CE5B5]" />
                          Tool Execution Pipeline ({msgTools.length})
                        </span>
                        {timelineOpen ? (
                          <ChevronDown className="h-4 w-4 text-[#6B7E77]" />
                        ) : (
                          <ChevronRight className="h-4 w-4 text-[#6B7E77]" />
                        )}
                      </button>
                      {timelineOpen && (
                        <div className="divide-y divide-[#16201C] border-t border-[#16201C]">
                          {msgTools.map((te, idx) => (
                            <div key={te.id} className="space-y-2 px-4 py-3 text-xs">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex items-center gap-2">
                                  <span className="font-mono text-[10px] text-[#5B6E67]">
                                    0{idx + 1}
                                  </span>
                                  <code className="rounded border border-[#22332D] bg-[#070C0A] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[#7CFFD9]">
                                    {te.tool_name}
                                  </code>
                                  <span className="text-[#99ACA5]">{te.purpose}</span>
                                </div>
                                <div className="flex items-center gap-2 font-mono text-[10px]">
                                  <span
                                    className={`rounded border px-1.5 py-0.5 uppercase ${
                                      te.status === "success"
                                        ? "border-[#1A4A3C] bg-[#0B231C] text-[#2CE5B5]"
                                        : "border-[#5A2024] bg-[#240D0F] text-[#FF6B73]"
                                    }`}
                                  >
                                    {te.status}
                                  </span>
                                  <span className="text-[#6B7E77]">{te.duration_ms}ms</span>
                                </div>
                              </div>
                              <div className="grid gap-2 font-mono text-[11px] text-[#889B94] sm:grid-cols-2">
                                <div className="overflow-x-auto rounded border border-[#17211D] bg-[#060A08] p-2">
                                  <span className="text-[#5C7069]">in </span>
                                  {JSON.stringify(te.input_summary)}
                                </div>
                                <div className="overflow-x-auto rounded border border-[#17211D] bg-[#060A08] p-2">
                                  <span className="text-[#5C7069]">out </span>
                                  {JSON.stringify(te.result_summary)}
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Expandable Evidence Citations */}
                  {evidence.length > 0 && (
                    <div className="overflow-hidden rounded-lg border border-[#1A2420] bg-[#0C1210]">
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedEvidence((prev) => ({
                            ...prev,
                            [msg.id]: !evidenceOpen,
                          }))
                        }
                        className="flex w-full items-center justify-between px-4 py-2.5 text-left text-xs font-medium text-[#CBD6D2] hover:bg-[#101815]"
                      >
                        <span className="flex items-center gap-2">
                          <ScrollText className="h-3.5 w-3.5 text-[#2CE5B5]" />
                          Cited Evidence & Runbook Passages ({evidence.length})
                        </span>
                        {evidenceOpen ? (
                          <ChevronDown className="h-4 w-4 text-[#6B7E77]" />
                        ) : (
                          <ChevronRight className="h-4 w-4 text-[#6B7E77]" />
                        )}
                      </button>
                      {evidenceOpen && (
                        <div className="divide-y divide-[#16201C] border-t border-[#16201C]">
                          {evidence.map((ev) => (
                            <div key={`${ev.type}-${ev.id}`} className="px-4 py-3 text-xs">
                              <div className="flex items-center justify-between gap-2">
                                <span className="inline-flex items-center gap-1.5 font-medium text-[#E1EAE6]">
                                  {ev.type === "document_chunk" ? (
                                    <FileText className="h-3.5 w-3.5 text-[#2CE5B5]" />
                                  ) : (
                                    <ScrollText className="h-3.5 w-3.5 text-[#7AA296]" />
                                  )}
                                  {ev.label}
                                </span>
                                <span className="font-mono text-[10px] uppercase text-[#647770]">
                                  {ev.timestamp
                                    ? new Date(ev.timestamp).toLocaleString()
                                    : ev.type}
                                </span>
                              </div>
                              <p className="mt-1.5 break-words font-mono text-[11px] leading-relaxed text-[#92A59E]">
                                {ev.summary}
                              </p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}

          {sending && (
            <div className="flex items-center gap-3 rounded-lg border border-[#1E473B] bg-[#0B201A] px-4 py-3 text-xs font-medium text-[#7CFFD9]">
              <div className="h-4 w-4 animate-spin rounded-full border-2 border-[#1A4A3C] border-t-[#2CE5B5]" />
              Querying logs, probing service endpoints, and retrieving runbook citations...
            </div>
          )}

          {chatError && (
            <div
              role="alert"
              className="rounded-lg border border-[#5A2024] bg-[#210D0F] px-4 py-3 text-xs text-[#FF8C92]"
            >
              <strong className="font-semibold">Investigation error:</strong> {chatError}
            </div>
          )}
        </div>

        {/* Sticky Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleSend();
          }}
          className="border-t border-[#18221E] bg-[#0A100D] p-3.5"
        >
          <div className="flex gap-2.5">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={sending || !activeProject}
              placeholder="Ask OpsMate about errors, latency spikes, service health, or runbooks..."
              className="ops-input flex-1 rounded-md px-3.5 py-2.5 text-sm disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={sending || !input.trim() || !activeProject}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#2CE5B5] px-4 py-2.5 text-xs font-semibold text-[#05130E] transition-colors hover:bg-[#49F2C6] disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" />
              Investigate
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

export default function InvestigationsPage() {
  return (
    <AppShell>
      <Suspense
        fallback={
          <div className="p-6 font-mono text-xs text-[#7D948D]">Loading investigation console...</div>
        }
      >
        <InvestigationsContent />
      </Suspense>
    </AppShell>
  );
}
