"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useApp } from "./Providers";
import { Alert, Spinner } from "./ui";

type Q = { id: string; ordinal: number; text: string; answer: string };
type View = {
  status: string; language: string; expires_at: string; job: { title: string; organization: string };
  consent_interview: boolean; consent_training: boolean; questions: Q[]; answered: number; total: number;
};
const MAX = 4000;

/** The candidate's written interview. Used from the private tracking link and from the signed-in candidate space;
 *  only the API base path and the back link differ. */
export default function InterviewRoom({ base, back }: { base: string; back: { href: string; label: string } }) {
  const { t, locale } = useApp();
  const [v, setV] = useState<View | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [agree, setAgree] = useState(false);
  const [train, setTrain] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState<Record<string, boolean>>({});
  const fail = (e: unknown) => setError(e instanceof ApiError ? t(String(e.detail)) : t("Something went wrong"));
  const loaded = useRef(false);

  useEffect(() => {
    api<View>(base).then((d) => {
      setV(d);
      if (!loaded.current) { loaded.current = true; setAnswers(Object.fromEntries(d.questions.map((q) => [q.id, q.answer]))); }
    }).catch(fail); // eslint-disable-line react-hooks/exhaustive-deps
  }, [base]);

  const start = async () => {
    setError(""); setBusy(true);
    try { setV(await api<View>(`${base}/start`, { method: "POST", json: { consent_interview: true, consent_training: train } })); }
    catch (e) { fail(e); } finally { setBusy(false); }
  };
  const save = async (id: string) => {
    try { await api(`${base}/answer`, { method: "POST", json: { question_id: id, text: answers[id] || "" } }); setSaved((s) => ({ ...s, [id]: true })); }
    catch (e) { fail(e); }
  };
  const finish = async () => {
    setError(""); setBusy(true);
    try {
      for (const q of v!.questions) await api(`${base}/answer`, { method: "POST", json: { question_id: q.id, text: answers[q.id] || "" } });
      setV(await api<View>(`${base}/complete`, { method: "POST" }));
    } catch (e) { fail(e); } finally { setBusy(false); setConfirming(false); }
  };

  const backLink = <Link href={back.href} className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-ink">← {back.label}</Link>;
  if (!v) return error ? <div className="mx-auto max-w-2xl space-y-3">{backLink}<Alert>{error}</Alert></div> : <Spinner />;
  const answered = v.questions.filter((q) => (answers[q.id] || "").trim()).length;
  const pct = v.total ? Math.round((answered / v.total) * 100) : 0;
  const done = v.status === "completed" || v.status === "evaluated";

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {backLink}
      <header className="space-y-1">
        <p className="eyebrow">{t("AI interview")}</p>
        <h1 className="h1">{t("Short written interview")}</h1>
        <p className="text-sm text-slate-600">{v.job.title} · {v.job.organization}</p>
      </header>
      {error && <Alert>{error}</Alert>}
      {v.status === "expired" && <Alert kind="warning">{t("This interview link has expired")}</Alert>}

      {done && (
        <div className="card space-y-2 border-emerald-200 bg-emerald-50/60 text-center">
          <p className="text-lg font-semibold text-emerald-900">{t("Your answers were sent")}</p>
          <p className="text-sm text-emerald-900/80">{t("Thank you. The recruiter will read them; a person makes every decision.")}</p>
          <p className="text-xs text-emerald-900/70">{t("{n} of {m} questions answered", { n: v.answered, m: v.total })}</p>
        </div>
      )}

      {v.status === "invited" && (
        <div className="card space-y-5">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="panel"><p className="text-2xl font-semibold">{v.total}</p><p className="text-xs text-slate-500">{t("questions")}</p></div>
            <div className="panel"><p className="text-2xl font-semibold">~{Math.max(5, v.total * 3)} min</p><p className="text-xs text-slate-500">{t("in writing, at your pace")}</p></div>
            <div className="panel"><p className="text-sm font-semibold">{new Date(v.expires_at).toLocaleDateString(locale)}</p><p className="text-xs text-slate-500">{t("deadline")}</p></div>
          </div>
          <p className="text-sm text-slate-700">{t("The recruiter invited you to answer a few questions in writing. They come from the points the CV did not make clear.")}</p>
          <ul className="space-y-2 text-sm text-slate-700">
            <li className="flex gap-2"><span className="text-emerald-600">✓</span>{t("A good interview can only add to your score. A weak or missing answer never lowers it.")}</li>
            <li className="flex gap-2"><span className="text-emerald-600">✓</span>{t("An AI helps to rate your answers; the recruiter sees the ratings and your answers, and decides.")}</li>
            <li className="flex gap-2"><span className="text-emerald-600">✓</span>{t("Optional: you can decline and your application stays as it is.")}</li>
          </ul>
          <div className="space-y-3 border-t border-slate-100 pt-4">
            <label className="flex items-start gap-3 text-sm"><input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand-600" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
              <span>{t("I agree that my answers are processed by an AI and shown to the recruiter for this application.")}</span></label>
            <label className="flex items-start gap-3 text-sm text-slate-600"><input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand-600" checked={train} onChange={(e) => setTrain(e.target.checked)} />
              <span>{t("Optional, separate: the recruiter's ratings of my answers may be used (without my name) to improve the rating model. I can say no and still take part.")}</span></label>
          </div>
          <div className="flex justify-end"><button className="btn-primary" disabled={!agree || busy} onClick={start}>{t("Start the interview")} →</button></div>
        </div>
      )}

      {v.status === "started" && (
        <div className="space-y-4">
          <div className="sticky top-16 z-10 -mx-1 rounded-xl border border-slate-200 bg-white/95 px-4 py-3 shadow-sm backdrop-blur lg:top-4">
            <div className="flex items-center justify-between text-sm">
              <span className="font-medium">{t("{n} of {m} answered", { n: answered, m: v.total })}</span>
              <span className="text-slate-500">{t("Saved as you go")}</span>
            </div>
            <div className="mt-2 h-1.5 rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-brand-600 transition-all" style={{ width: `${pct}%` }} /></div>
          </div>
          <p className="muted">{t("Answer in your own words, with concrete examples (what you did, with which tools, and the result). You can skip a question.")}</p>
          {v.questions.map((q) => {
            const len = (answers[q.id] || "").length;
            return (
              <div key={q.id} className="card space-y-3">
                <div className="flex gap-3">
                  <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-semibold ${len ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-600"}`}>{q.ordinal}</span>
                  <label htmlFor={`q_${q.id}`} className="pt-0.5 text-sm font-medium leading-relaxed text-ink">{q.text}</label>
                </div>
                <textarea id={`q_${q.id}`} className="input min-h-32" maxLength={MAX} value={answers[q.id] || ""} placeholder={t("Your answer…")}
                  onChange={(e) => { setAnswers((a) => ({ ...a, [q.id]: e.target.value })); setSaved((s) => ({ ...s, [q.id]: false })); }}
                  onBlur={() => save(q.id)} />
                <p className="text-end text-xs text-slate-400">{len}/{MAX}{saved[q.id] ? ` · ${t("saved")}` : ""}</p>
              </div>
            );
          })}
          <div className="card flex flex-wrap items-center justify-between gap-3">
            {confirming ? (
              <>
                <p className="text-sm text-slate-700">{t("Send your answers? You cannot change them afterwards.")}</p>
                <div className="flex gap-2">
                  <button className="btn-secondary" disabled={busy} onClick={() => setConfirming(false)}>{t("Keep editing")}</button>
                  <button className="btn-primary" disabled={busy} onClick={finish}>{busy ? t("Sending…") : t("Yes, send")}</button>
                </div>
              </>
            ) : (
              <>
                <p className="text-sm text-slate-600">{t("{n} of {m} answered", { n: answered, m: v.total })}</p>
                <button className="btn-primary" disabled={busy || answered === 0} onClick={() => setConfirming(true)}>{t("Send my answers")}</button>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
