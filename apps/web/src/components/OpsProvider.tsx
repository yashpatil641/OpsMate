"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { CheckCircle2, Info, XCircle } from "lucide-react";
import { ApiError, apiFetch } from "@/lib/api";
import type { Organization, Project, User } from "@/lib/types";

interface ToastMessage {
  id: number;
  kind: "success" | "error" | "info";
  text: string;
}

interface OpsContextValue {
  user: User | null;
  organizations: Organization[];
  projects: Project[];
  activeProject: Project | null;
  loading: boolean;
  setActiveProjectId: (id: string) => void;
  refreshWorkspace: () => Promise<void>;
  logout: () => Promise<void>;
  notify: (kind: "success" | "error" | "info", text: string) => void;
}

const OpsContext = createContext<OpsContextValue | null>(null);
const ACTIVE_PROJECT_KEY = "opsmate_active_project_id";

export function OpsProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProjectId, setActiveProjectIdState] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const notify = useCallback((kind: "success" | "error" | "info", text: string) => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev, { id, kind, text }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const refreshWorkspace = useCallback(async () => {
    try {
      const me = await apiFetch<{ user: User }>("/auth/me");
      setUser(me.user);
      const [orgs, projs] = await Promise.all([
        apiFetch<Organization[]>("/organizations"),
        apiFetch<Project[]>("/projects"),
      ]);
      setOrganizations(orgs);
      setProjects(projs);

      const savedId =
        typeof window !== "undefined" ? window.localStorage.getItem(ACTIVE_PROJECT_KEY) : null;
      if (savedId && projs.some((p) => p.id === savedId)) {
        setActiveProjectIdState(savedId);
      } else if (projs.length > 0) {
        setActiveProjectIdState(projs[0].id);
        if (typeof window !== "undefined") {
          window.localStorage.setItem(ACTIVE_PROJECT_KEY, projs[0].id);
        }
      } else {
        setActiveProjectIdState(null);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
        setOrganizations([]);
        setProjects([]);
        setActiveProjectIdState(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshWorkspace();
  }, [refreshWorkspace]);

  const setActiveProjectId = useCallback((id: string) => {
    setActiveProjectIdState(id);
    if (typeof window !== "undefined") {
      window.localStorage.setItem(ACTIVE_PROJECT_KEY, id);
    }
  }, []);

  const logout = useCallback(async () => {
    await apiFetch("/auth/logout", { method: "POST" });
    setUser(null);
    setOrganizations([]);
    setProjects([]);
    setActiveProjectIdState(null);
  }, []);

  const activeProject = useMemo(
    () => projects.find((p) => p.id === activeProjectId) || projects[0] || null,
    [projects, activeProjectId]
  );

  const value = useMemo(
    () => ({
      user,
      organizations,
      projects,
      activeProject,
      loading,
      setActiveProjectId,
      refreshWorkspace,
      logout,
      notify,
    }),
    [
      user,
      organizations,
      projects,
      activeProject,
      loading,
      setActiveProjectId,
      refreshWorkspace,
      logout,
      notify,
    ]
  );

  return (
    <OpsContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed right-5 bottom-5 z-50 flex max-w-sm flex-col gap-2"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto flex items-start gap-2.5 rounded-lg border px-4 py-3 text-xs font-medium shadow-2xl backdrop-blur-md transition-all ${
              t.kind === "error"
                ? "border-[#5A2024] bg-[#1D0B0D]/95 text-[#FF8C92]"
                : t.kind === "success"
                ? "border-[#1C5242] bg-[#0B201A]/95 text-[#7CFFD9]"
                : "border-[#24322D] bg-[#0E1613]/95 text-[#DDE7E3]"
            }`}
          >
            {t.kind === "error" ? (
              <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#FF6B73]" />
            ) : t.kind === "success" ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#2CE5B5]" />
            ) : (
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#8FA39C]" />
            )}
            <span className="leading-relaxed">{t.text}</span>
          </div>
        ))}
      </div>
    </OpsContext.Provider>
  );
}

export function useOps() {
  const ctx = useContext(OpsContext);
  if (!ctx) {
    throw new Error("useOps must be used inside OpsProvider");
  }
  return ctx;
}
