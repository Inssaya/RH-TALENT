"use client";
import Link from "next/link";
import { useCallback, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useApp } from "./Providers";
import Turnstile, { turnstileEnabled } from "./Turnstile";
import { Alert } from "./ui";

type Extracted = { full_name: string; email: string; phone: string };

export default function ApplyPanel({ slug, open }: { slug: string; open: boolean }) {
  const { t, user, locale } = useApp();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState<{ token?: string } | null>(null);
  const [cfToken, setCfToken] = useState("");
  const onCfToken = useCallback((t: string) => setCfToken(t), []);

  // Guest flow, step 1: hold the picked CV file and the extracted preview across the two steps,
  // so the guest never has to re-pick the file to confirm.
  const [cv, setCv] = useState<File | null>(null);
  const [extracted, setExtracted] = useState<Extracted | null>(null);

  if (!open) return <div className="card"><Alert kind="info">{t("This job is closed.")}</Alert></div>;
  if (done) {
    return (
      <div className="card space-y-3">
        <Alert kind="success">{t("Application received. A confirmation e-mail with your tracking link is on its way.")}</Alert>
        {done.token
          ? <Link className="btn-primary w-full" href={`/track/${done.token}`}>{t("Track my application")}</Link>
          : <Link className="btn-primary w-full" href="/candidate">{t("My applications")}</Link>}
      </div>
    );
  }

  const oneClick = async () => {
    setBusy(true); setError("");
    try {
      await api(`/candidate/apply/${slug}`, { method: "POST" });
      setDone({});
    } catch (e) {
      setError(e instanceof ApiError ? t(String(e.detail)) : t("Something went wrong"));
    } finally { setBusy(false); }
  };

  // Guest step 1: send the CV alone to extract-cv, get back an editable preview.
  const analyze = async () => {
    if (!cv) { setError(t("Choose a CV file first.")); return; }
    setBusy(true); setError("");
    try {
      const fd = new FormData();
      fd.set("file", cv);
      if (cfToken) fd.set("turnstile", cfToken);
      const r = await api<Extracted>(`/public/jobs/${slug}/extract-cv`, { method: "POST", body: fd });
      setExtracted(r);
    } catch (e) {
      setError(e instanceof ApiError ? t(String(e.detail)) : t("Something went wrong"));
    } finally { setBusy(false); }
  };

  // Guest step 2: resubmit the SAME held File plus the (possibly edited) fields to the unchanged /apply endpoint.
  const confirm = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!cv) { setError(t("Choose a CV file first.")); return; }
    setBusy(true); setError("");
    const fd = new FormData(e.currentTarget);
    fd.set("file", cv);
    fd.set("locale", locale);
    fd.set("consent", fd.get("consent") ? "true" : "false");
    if (cfToken) fd.set("turnstile", cfToken);
    try {
      const r = await api<{ tracking_token: string }>(`/public/jobs/${slug}/apply`, { method: "POST", body: fd });
      setDone({ token: r.tracking_token });
    } catch (err) {
      setError(err instanceof ApiError ? t(String(err.detail)) : t("Something went wrong"));
    } finally { setBusy(false); }
  };

  if (user?.role === "recruiter" || user?.role === "platform_admin") {
    return <div className="card"><p className="muted">{t("You are signed in as an employer. Sign out to apply.")}</p></div>;
  }

  return (
    <div className="card sticky top-4 space-y-4">
      <h2 className="h2">{t("Apply")}</h2>
      {error && <Alert>{error}</Alert>}
      {user?.role === "candidate" && (
        <>
          <button className="btn-primary w-full" onClick={oneClick} disabled={busy || !user.email_verified}>{t("Apply in one click")}</button>
          {!user.email_verified && <Alert kind="warning">{t("Confirm your e-mail address (link sent at sign-up) to apply in one click.")}</Alert>}
          <p className="muted">{t("Uses the CV of your profile.")} <Link href="/candidate" className="text-brand-700 underline">{t("My space")}</Link></p>
        </>
      )}
      {!user && !extracted && (
        <div className="space-y-3">
          <div>
            <label className="label" htmlFor="cv-file">{t("CV (PDF, Word, photo or scan, 10 MB max)")}</label>
            <input id="cv-file" type="file" className="input"
                   accept=".pdf,.docx,.odt,.rtf,.txt,.png,.jpg,.jpeg,application/pdf,image/*"
                   onChange={(e) => setCv(e.target.files?.[0] || null)} />
          </div>
          <Turnstile onToken={onCfToken} />
          <button type="button" className="btn-primary w-full" onClick={analyze}
                  disabled={busy || !cv || (turnstileEnabled() && !cfToken)}>
            {busy ? "…" : t("Analyze my CV")}
          </button>
          <p className="muted">{t("No account needed. We'll read your CV and show you what we found before anything is sent.")}</p>
        </div>
      )}
      {!user && extracted && (
        <form onSubmit={confirm} className="space-y-3">
          <Alert kind="info">{t("Is this you? You can correct anything before sending your application.")}</Alert>
          <div><label className="label" htmlFor="full_name">{t("Full name")}</label>
            <input id="full_name" name="full_name" required minLength={2} className="input" autoComplete="name" defaultValue={extracted.full_name} /></div>
          <div><label className="label" htmlFor="email">{t("E-mail")}</label>
            <input id="email" name="email" type="email" required className="input" autoComplete="email" defaultValue={extracted.email} /></div>
          <div><label className="label" htmlFor="phone">{t("Phone (optional)")}</label>
            <input id="phone" name="phone" type="tel" className="input" autoComplete="tel" defaultValue={extracted.phone} /></div>
          <p className="muted">{t("CV")}: {cv?.name} <button type="button" className="text-brand-700 underline" onClick={() => { setExtracted(null); }}>{t("Change")}</button></p>
          <label className="flex items-start gap-2 text-sm text-slate-600">
            <input type="checkbox" name="consent" required className="mt-1" />
            <span>{t("I have read the privacy notice and agree that my application is processed for this job. An AI ranks applications; a human takes every decision.")}{" "}
              <Link href="/legal/privacy" className="text-brand-700 underline" target="_blank">{t("Privacy and your rights")}</Link></span>
          </label>
          <button className="btn-primary w-full" disabled={busy}>{busy ? "…" : t("Send my application")}</button>
        </form>
      )}
    </div>
  );
}
