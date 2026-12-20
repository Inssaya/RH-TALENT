"use client";
import { use, useEffect, useState } from "react";
import Link from "next/link";
import { api, ApiError } from "@/lib/api";
import { useApp } from "@/components/Providers";
import { Alert, Spinner } from "@/components/ui";

export default function Unsubscribe({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const { t } = useApp();
  const [state, setState] = useState<{ email: string; unsubscribed: boolean } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const base = `/public/unsubscribe/${token}`;

  useEffect(() => { api(base).then(setState).catch((e: ApiError) => setError(String(e.detail))); }, [base]);
  const post = async (suffix: string) => {
    setBusy(true); setError("");
    try { setState(await api(`${base}${suffix}`, { method: "POST" })); } catch (e) { setError(String((e as ApiError).detail)); } finally { setBusy(false); }
  };

  if (error) return <div className="mx-auto max-w-xl"><Alert>{t(error)}</Alert></div>;
  if (!state) return <Spinner />;
  return (
    <div className="mx-auto max-w-xl space-y-4">
      <h1 className="h1">{t("Optional e-mails")}</h1>
      <div className="card space-y-3">
        <p className="text-sm text-slate-600">{state.email}</p>
        {state.unsubscribed ? (
          <>
            <Alert kind="success">{t("You will no longer receive optional e-mails from TalentMatch (digests, reminders and job alerts).")}</Alert>
            <p className="muted">{t("You will still receive messages you need: e-mail verification, security notices and decisions about your applications.")}</p>
            <button className="btn-secondary" disabled={busy} onClick={() => post("/resubscribe")}>{t("I clicked by mistake, undo")}</button>
          </>
        ) : (
          <>
            <p className="text-sm">{t("Stop all optional e-mails (digests, reminders and job alerts) sent to this address?")}</p>
            <button className="btn-primary" disabled={busy} onClick={() => post("")}>{t("Unsubscribe")}</button>
          </>
        )}
        <div><Link href="/" className="text-sm text-brand-700 hover:underline">{t("Back to TalentMatch")}</Link></div>
      </div>
    </div>
  );
}
