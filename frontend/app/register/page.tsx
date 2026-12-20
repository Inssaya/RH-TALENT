"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useApp } from "@/components/Providers";
import Turnstile, { turnstileEnabled } from "@/components/Turnstile";
import { Alert } from "@/components/ui";

export default function Register() {
  const { t, refresh, locale } = useApp();
  const [role, setRole] = useState<"candidate" | "recruiter">("candidate");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [cfToken, setCfToken] = useState("");
  const [cvFile, setCvFile] = useState<File | null>(null);
  const onCfToken = useCallback((t: string) => setCfToken(t), []);
  useEffect(() => { if (new URLSearchParams(window.location.search).get("role") === "recruiter") setRole("recruiter"); }, []);

  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setBusy(true); setError("");
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
    try {
      await api("/auth/register", { method: "POST", json: {
        email: f.email, password: f.password, full_name: f.full_name, role, locale,
        organization_name: role === "recruiter" ? f.organization_name : null, accept_terms: !!f.accept_terms,
        ...(cfToken ? { turnstile: cfToken } : {}) } });
      await refresh();
      // Optional CV, candidate signup only: the account is already created and the register
      // response set the session cookie (same as login), so this can reuse the now-authenticated
      // session with the exact same call candidate/page.tsx's own CV upload makes. Best-effort —
      // never block getting into the app over a CV upload hiccup; the candidate can always add it
      // later from their profile.
      if (role === "candidate" && cvFile) {
        try {
          const fd = new FormData();
          fd.set("file", cvFile);
          await api("/candidate/profile/cv", { method: "POST", body: fd });
        } catch { /* best-effort: ignore, candidate can upload later from their profile */ }
      }
      window.location.href = role === "recruiter" ? "/recruiter" : "/candidate";
    } catch (err) { setError(t(String((err as ApiError).detail))); } finally { setBusy(false); }
  };

  return (
    <div className="mx-auto max-w-md space-y-4">
      <h1 className="h1">{t("Create an account")}</h1>
      <div className="grid grid-cols-2 gap-2" role="tablist">
        {(["candidate", "recruiter"] as const).map((r) => (
          <button key={r} role="tab" aria-selected={role === r} onClick={() => setRole(r)}
                  className={role === r ? "btn-primary" : "btn-secondary"}>{t(r === "candidate" ? "I am looking for a job" : "I am hiring")}</button>
        ))}
      </div>
      <form onSubmit={submit} className="card space-y-3">
        {error && <Alert>{error}</Alert>}
        <div><label className="label" htmlFor="full_name">{t("Full name")}</label><input id="full_name" name="full_name" required minLength={2} className="input" autoComplete="name" /></div>
        {role === "recruiter" && <div><label className="label" htmlFor="organization_name">{t("Company name")}</label><input id="organization_name" name="organization_name" required minLength={2} className="input" autoComplete="organization" /></div>}
        <div><label className="label" htmlFor="email">{t("E-mail")}</label><input id="email" name="email" type="email" required className="input" autoComplete="email" /></div>
        <div><label className="label" htmlFor="password">{t("Password (10 characters minimum)")}</label><input id="password" name="password" type="password" required minLength={10} className="input" autoComplete="new-password" /></div>
        {role === "candidate" && (
          <div><label className="label" htmlFor="cv">{t("CV (optional)")}</label>
            <input id="cv" type="file" className="input" accept=".pdf,.docx,.odt,.rtf,.txt,.png,.jpg,.jpeg,application/pdf,image/*"
                   onChange={(e) => setCvFile(e.target.files?.[0] || null)} />
            <p className="mt-1 text-xs text-slate-500">{t("Add it now, or upload it later from your profile.")}</p>
          </div>
        )}
        <label className="flex items-start gap-2 text-sm text-slate-600">
          <input type="checkbox" name="accept_terms" required className="mt-1" />
          <span>{t("I accept the terms of use and the privacy notice.")} <Link href="/legal/terms" className="text-brand-700 underline" target="_blank">{t("Terms of use")}</Link>{" · "}<Link href="/legal/privacy" className="text-brand-700 underline" target="_blank">{t("Privacy and your rights")}</Link></span>
        </label>
        <Turnstile onToken={onCfToken} />
        <button className="btn-primary w-full" disabled={busy || (turnstileEnabled() && !cfToken)}>{t("Create my account")}</button>
        <p className="text-sm"><Link href="/login" className="text-brand-700 hover:underline">{t("I already have an account")}</Link></p>
      </form>
    </div>
  );
}
