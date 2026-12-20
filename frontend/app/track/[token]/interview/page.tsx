"use client";
import { use, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, ApiError } from "@/lib/api";
import { useApp } from "@/components/Providers";
import { Alert, Spinner } from "@/components/ui";

type Q = { id: string; ordinal: number; text: string; answer: string };
type View = {
  status: string; language: string; expires_at: string; job: { title: string; organization: string };
  consent_interview: boolean; consent_training: boolean; questions: Q[]; answered: number; total: number;
};
const MAX = 4000;

export default function InterviewPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const { t, locale } = useApp();
  const [v, setV] = useState<View | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [agree, setAgree] = useState(false);
  const [train, setTrain] = useState(false);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState<Record<string, boolean>>({});
  const base = `/public/track/${token}/interview`;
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
    if (!window.confirm(t("Send your answers? You cannot change them afterwards."))) return;
    setError(""); setBusy(true);
    try {
      for (const q of v!.questions) await api(`${base}/answer`, { method: "POST", json: { question_id: q.id, text: answers[q.id] || "" } });
      setV(await api<View>(`${base}/complete`, { method: "POST" }));
    } catch (e) { fail(e); } finally { setBusy(false); }
  };

  if (!v) return error ? <div className="mx-auto max-w-xl space-y-3"><Alert>{error}</Alert><Link className="btn-secondary" href={`/track/${token}`}>{t("Back to my application")}</Link></div> : <Spinner />;
  const answered = v.questions.filter((q) => (answers[q.id] || "").trim()).length;
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <Link href={`/track/${token}`} className="text-sm text-brand-700 hover:underline">← {t("My application")}</Link>
      <h1 className="h1">{t("Short written interview")}</h1>
      <p className="muted">{v.job.title} · {v.job.organization}</p>
      {error && <Alert>{error}</Alert>}

      {v.status === "expired" && <Alert kind="warning">{t("This interview link has expired")}</Alert>}
      {(v.status === "completed" || v.status === "evaluated") && (
        <Alert kind="success">{t("Thank you, your answers were sent. The recruiter will read them; a person makes every decision.")}</Alert>
      )}

      {v.status === "invited" && (
        <div className="card space-y-3">
          <p className="text-sm">{t("The recruiter invited you to answer a few questions in writing. They come from the points the CV did not make clear.")}</p>
          <ul className="list-disc space-y-1 ps-5 text-sm text-slate-700">
            <li>{t("Optional: you can decline and your application stays as it is.")}</li>
            <li>{t("An AI helps to rate your answers; the recruiter sees the ratings and your answers, and decides.")}</li>
            <li>{t("A good interview can only add to your score. A weak or missing answer never lowers it.")}</li>
            <li>{t("Link valid until")} {new Date(v.expires_at).toLocaleDateString(locale)} · {v.total} {t("questions")}</li>
          </ul>
          <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
            <span>{t("I agree that my answers are processed by an AI and shown to the recruiter for this application.")}</span></label>
          <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={train} onChange={(e) => setTrain(e.target.checked)} />
            <span>{t("Optional, separate: the recruiter's ratings of my answers may be used (without my name) to improve the rating model. I can say no and still take part.")}</span></label>
          <button className="btn-primary" disabled={!agree || busy} onClick={start}>{t("Start the interview")}</button>
        </div>
      )}

      {v.status === "started" && (
        <div className="space-y-4">
          <p className="muted">{t("Answer in your own words, with concrete examples (what you did, with which tools, and the result). You can skip a question. Your answers are saved as you go.")}</p>
          {v.questions.map((q) => (
            <div key={q.id} className="card space-y-2">
              <label htmlFor={`q_${q.id}`} className="block text-sm font-medium">{q.ordinal + 1}. {q.text}</label>
              <textarea id={`q_${q.id}`} className="input min-h-32" maxLength={MAX} value={answers[q.id] || ""}
                onChange={(e) => { setAnswers((a) => ({ ...a, [q.id]: e.target.value })); setSaved((s) => ({ ...s, [q.id]: false })); }}
                onBlur={() => save(q.id)} />
              <p className="text-xs text-slate-400">{(answers[q.id] || "").length}/{MAX}{saved[q.id] ? ` · ${t("saved")}` : ""}</p>
            </div>
          ))}
          <div className="flex items-center gap-3">
            <button className="btn-primary" disabled={busy || answered === 0} onClick={finish}>{t("Send my answers")}</button>
            <span className="muted">{answered}/{v.total} {t("answered")}</span>
          </div>
        </div>
      )}
    </div>
  );
}
