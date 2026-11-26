"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { ApiError, apiFetch } from "@/lib/api";
import { useOps } from "@/components/OpsProvider";

export default function RegisterPage() {
  const { user, loading, refreshWorkspace } = useOps();
  const router = useRouter();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && user) {
      router.replace("/");
    }
  }, [loading, user, router]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await apiFetch("/auth/register", {
        method: "POST",
        body: JSON.stringify({
          display_name: displayName,
          email,
          password,
        }),
      });
      await refreshWorkspace();
      router.push("/onboarding");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="ops-ambient-canvas relative flex min-h-screen flex-col justify-between px-4 py-8">
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-md border border-[#2CE5B5]/40 bg-[#0D231C]">
            <span className="h-2.5 w-2.5 rounded-xs bg-[#2CE5B5] shadow-[0_0_12px_rgba(44,229,181,0.8)]" />
          </div>
          <span className="text-sm font-semibold tracking-tight text-[#F2F6F4]">OpsMate</span>
        </div>
        <span className="font-mono text-[11px] uppercase tracking-[0.16em] text-[#6F827B]">
          Workspace Provisioning
        </span>
      </div>

      <div className="mx-auto my-8 w-full max-w-md rounded-xl border border-[#1B2622] bg-[#0C1210]/95 p-8 shadow-2xl backdrop-blur-md">
        <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#2CE5B5]">
          New Organization
        </span>
        <h1 className="mt-2 text-2xl font-normal tracking-[-0.03em] text-[#EEF3F1]">
          Create your <span className="text-[#2CE5B5]">OpsMate</span> account
        </h1>
        <p className="mt-1 text-xs text-[#869992]">
          Set up your organization, register services, and issue scoped MCP tokens.
        </p>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-md border border-[#5A2024] bg-[#210D0F] px-3 py-2 text-xs text-[#FF8C92]"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label
              htmlFor="reg-name"
              className="mb-1.5 block font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]"
            >
              Full name
            </label>
            <input
              id="reg-name"
              type="text"
              required
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Alex Mercer"
              className="ops-input w-full rounded-md px-3.5 py-2.5 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="reg-email"
              className="mb-1.5 block font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]"
            >
              Work email
            </label>
            <input
              id="reg-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="alex@company.dev"
              className="ops-input w-full rounded-md px-3.5 py-2.5 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="reg-password"
              className="mb-1.5 block font-mono text-[10px] uppercase tracking-[0.14em] text-[#7D948D]"
            >
              Password (minimum 8 characters)
            </label>
            <input
              id="reg-password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="ops-input w-full rounded-md px-3.5 py-2.5 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-[#2CE5B5] py-2.5 text-xs font-semibold text-[#05130E] transition-colors hover:bg-[#49F2C6] disabled:opacity-60"
          >
            {submitting ? "Creating account..." : "Create account"}{" "}
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </form>

        <div className="mt-5 border-t border-[#18221E] pt-4 text-center text-xs text-[#7B8E87]">
          Already registered?{" "}
          <Link href="/login" className="font-medium text-[#2CE5B5] hover:underline">
            Sign in
          </Link>
        </div>
      </div>

      <div className="mx-auto flex w-full max-w-6xl items-center justify-between font-mono text-[10px] uppercase tracking-[0.16em] text-[#556660]">
        <span>Argon2id + HttpOnly Sessions</span>
        <span>Streamable HTTP MCP</span>
      </div>
    </div>
  );
}
