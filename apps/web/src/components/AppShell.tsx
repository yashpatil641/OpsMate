"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  ArrowRight,
  BookOpen,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareCode,
  ScrollText,
  Settings,
  ShieldCheck,
  X,
} from "lucide-react";
import { useOps } from "@/components/OpsProvider";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/investigations", label: "Investigations", icon: MessageSquareCode },
  { href: "/services", label: "Services", icon: Activity },
  { href: "/logs", label: "Logs", icon: ScrollText },
  { href: "/knowledge", label: "Knowledge", icon: BookOpen },
  { href: "/settings", label: "Settings", icon: Settings },
];

function OpsBrandMark() {
  return (
    <div className="flex items-center gap-2.5">
      <div className="flex h-7 w-7 items-center justify-center rounded-md border border-[#2CE5B5]/40 bg-[#0D231C]">
        <span className="h-2.5 w-2.5 rounded-xs bg-[#2CE5B5] shadow-[0_0_12px_rgba(44,229,181,0.8)]" />
      </div>
      <div className="flex items-baseline gap-1.5">
        <span className="text-sm font-semibold tracking-tight text-[#F2F6F4]">OpsMate</span>
        <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#2CE5B5]">
          ops
        </span>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, projects, activeProject, setActiveProjectId, loading, logout } = useOps();
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    } else if (!loading && user && projects.length === 0 && pathname !== "/onboarding" && pathname !== "/settings") {
      router.replace("/onboarding");
    }
  }, [loading, user, projects.length, pathname, router]);

  if (loading || !user) {
    return (
      <div className="ops-ambient-canvas flex min-h-screen items-center justify-center">
        <div className="flex items-center gap-3 rounded-lg border border-[#1E2B26] bg-[#0C1210]/90 px-5 py-3.5 shadow-2xl backdrop-blur-md">
          <div className="h-4 w-4 animate-spin rounded-full border-2 border-[#1F342D] border-t-[#2CE5B5]" />
          <span className="font-mono text-xs tracking-wide text-[#9BB0A8]">
            Initializing OpsMate workspace...
          </span>
        </div>
      </div>
    );
  }

  return (
    <div className="ops-ambient-canvas flex min-h-screen text-[#EEF3F1]">
      {/* Desktop Rail */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-[#18221E] bg-[#080D0B]/90 backdrop-blur-md lg:flex">
        <div className="flex h-14 items-center justify-between border-b border-[#18221E] px-5">
          <Link href="/" className="hover:opacity-90">
            <OpsBrandMark />
          </Link>
        </div>

        {/* Project Switcher */}
        <div className="border-b border-[#18221E] p-3.5">
          <label
            htmlFor="sidebar-project-select"
            className="mb-1.5 block font-mono text-[10px] font-medium uppercase tracking-[0.16em] text-[#6B7E77]"
          >
            Active Project
          </label>
          {projects.length > 0 ? (
            <select
              id="sidebar-project-select"
              value={activeProject?.id || ""}
              onChange={(e) => setActiveProjectId(e.target.value)}
              className="ops-input w-full rounded-md px-2.5 py-2 text-xs font-medium text-[#EEF3F1]"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id} className="bg-[#0C1210] text-[#EEF3F1]">
                  {p.organization_name ? `${p.organization_name} / ` : ""}
                  {p.name}
                </option>
              ))}
            </select>
          ) : (
            <Link
              href="/onboarding"
              className="block rounded-md border border-dashed border-[#263832] px-3 py-2 text-xs text-[#9AB0A8] hover:border-[#2CE5B5]/50 hover:text-[#2CE5B5]"
            >
              + Create first project
            </Link>
          )}
        </div>

        <nav className="flex-1 space-y-0.5 p-3" aria-label="Primary Navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`group flex items-center justify-between rounded-md px-3 py-2 text-xs font-medium transition-all ${
                  active
                    ? "border border-[#1E473B] bg-[#0D211B] text-[#7CFFD9]"
                    : "border border-transparent text-[#8B9D96] hover:border-[#1B2622] hover:bg-[#0E1512] hover:text-[#EEF3F1]"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon
                    className={`h-4 w-4 shrink-0 transition-colors ${
                      active ? "text-[#2CE5B5]" : "text-[#63756F] group-hover:text-[#A9BCB5]"
                    }`}
                  />
                  {item.label}
                </span>
                {active && <span className="h-1.5 w-1.5 rounded-full bg-[#2CE5B5]" />}
              </Link>
            );
          })}
        </nav>

        <div className="space-y-3 border-t border-[#18221E] p-3.5">
          <div className="flex items-center gap-2 rounded-md border border-[#172A24] bg-[#0A1713] px-2.5 py-2 font-mono text-[10px] tracking-wide text-[#7BA99B]">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-[#2CE5B5]" />
            <span>READ-ONLY TOOL BOUNDARY</span>
          </div>
          <div className="flex items-center justify-between px-1">
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-[#EEF3F1]">{user.display_name}</p>
              <p className="truncate font-mono text-[11px] text-[#6B7E77]">{user.email}</p>
            </div>
            <button
              type="button"
              onClick={async () => {
                await logout();
                router.push("/login");
              }}
              title="Sign out"
              className="rounded-md border border-transparent p-1.5 text-[#758982] transition-colors hover:border-[#24322D] hover:bg-[#101815] hover:text-[#EEF3F1]"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/75 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-50 flex w-64 flex-col border-r border-[#1A2420] bg-[#080D0B] text-[#EEF3F1]">
            <div className="flex h-14 items-center justify-between border-b border-[#18221E] px-4">
              <OpsBrandMark />
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded p-1 text-[#7D918A] hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 space-y-1 p-3">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active =
                  item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-xs font-medium ${
                      active
                        ? "border border-[#1E473B] bg-[#0D211B] text-[#7CFFD9]"
                        : "text-[#8B9D96] hover:bg-[#0E1512] hover:text-white"
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-[#18221E] bg-[#070B09]/80 px-4 backdrop-blur-md lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="rounded-md border border-[#1E2A25] p-1.5 text-[#9BB0A8] hover:bg-[#101815] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            {activeProject ? (
              <div className="flex items-center gap-2.5 text-xs">
                <span className="font-mono uppercase tracking-[0.14em] text-[#687A74]">
                  Workspace
                </span>
                <span className="text-[#2B3B35]">/</span>
                <span className="font-medium text-[#EEF3F1]">{activeProject.name}</span>
                <span className="hidden rounded border border-[#1E2B26] bg-[#0D1512] px-2 py-0.5 font-mono text-[11px] text-[#8FA49C] sm:inline-block">
                  {activeProject.slug}
                </span>
                {activeProject.role && (
                  <span className="rounded border border-[#1A4A3C] bg-[#0B231C] px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-[#2CE5B5]">
                    {activeProject.role}
                  </span>
                )}
              </div>
            ) : (
              <span className="font-mono text-xs uppercase tracking-[0.14em] text-[#8B9D96]">
                Workspace Setup
              </span>
            )}
          </div>
          <div className="flex items-center gap-2.5">
            <Link
              href="/onboarding"
              className="hidden rounded-md border border-[#1E2A25] bg-[#0C1210] px-3 py-1.5 text-xs font-medium text-[#A9BCB5] transition-colors hover:border-[#2C3E37] hover:text-white sm:inline-block"
            >
              Setup guide
            </Link>
            <Link
              href="/investigations"
              className="inline-flex items-center gap-1.5 rounded-md bg-[#2CE5B5] px-3.5 py-1.5 text-xs font-semibold text-[#05130E] transition-colors hover:bg-[#49F2C6]"
            >
              Investigate <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
