"use client";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useApp } from "./Providers";
import { Alert, Bar } from "./ui";

const LEVEL_CLS: Record<string, string> = {
  strong: "bg-emerald-100 text-emerald-800", partial: "bg-amber-100 text-amber-900",
  weak: "bg-red-100 text-red-800", none: "bg-slate-200 text-slate-700",
};
const LEVEL_LABEL: Record<string, string> = { strong: "Strong answer", partial: "Partial answer", weak: "Weak answer", none: "No answer" };
const FLAG_LABEL: Record<string, string> = {
  no_answer: "No answer given", very_short: "Very short answer", unverified_evidence: "Some quotes could not be verified in the answer",
  injection_suspected: "The answer contained instructions aimed at the grader (ignored)",
};
const STATUS_LABEL: Record<string, string> = {
  invited: "Invited, not started", started: "In progress", completed: "Completed, being evaluated",
  evaluated: "Evaluated", expired: "Link expired",
};
const CV_STATE: Record<string, string> = { listed: "Listed on the CV without context", missing: "Not on the CV" };
const ENGINE: Record<string, string> = {
  verified: "Confirmed by the CV and the interview", practical_supported: "Practical experience described in the interview",
  practical_claimed: "Practical experience claimed, not on the CV", knowledge_only: "Knows the topic, no practical experience shown",
  needs_review: "Needs your review", cv_only: "CV only", unclear: "Unclear", unknown: "Not demonstrated",
};

export default function InterviewPanel({ applicationId, canInvite, onChanged }: { applicationId: string; canInvite: boolean; onChanged?: () => void }) {
  const { t, locale } = useApp();
  const [iv, setIv] = useState<any>(undefined);
  const [error, setError] = useState("");
  const [lang, setLang] = useState("en");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api(`/applications/${applicationId}/interview`).then((r) => setIv(r.interview)).catch(() => setIv(null)), [applicationId]);
  useEffect(() => { load(); }, [load]);

  const run = async (fn: () => Promise<any>) => {
    setError(""); setBusy(true);
    try { const r = await fn(); if (r?.interview !== undefined) setIv(r.interview); onChanged?.(); }
    catch (e) { setError(e instanceof ApiError ? t(String(e.detail)) : t("Something went wrong")); }
    finally { setBusy(false); }
  };

  if (iv === undefined) return null;
  return (
    <section className="card space-y-3 lg:col-span-2" aria-labelledby="interview-h">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="interview-h" className="h2">{t("AI interview")}</h2>
        {iv && <span className="chip">{t(STATUS_LABEL[iv.status] || iv.status)}</span>}
        {iv && iv.ended_reason === "left" && <span className="chip bg-amber-50 text-amber-800">{t("Ended: the candidate left the page")}</span>}
      </div>
      {error && <Alert>{error}</Alert>}

      {!iv && (
        <div className="space-y-2">
          <p className="muted">{t("Ask this candidate short written questions about the gaps found in the CV. Nothing is sent unless you press the button, and the candidate can decline.")}</p>
          {canInvite ? (
            <div className="flex flex-wrap items-end gap-2">
              <div><label className="label" htmlFor="iv_lang">{t("Interview language")}</label>
                <select id="iv_lang" className="input" value={lang} onChange={(e) => setLang(e.target.value)}>
                  <option value="en">English</option><option value="fr">Français</option></select></div>
              <button className="btn-primary" disabled={busy} onClick={() => run(() => api(`/applications/${applicationId}/interview/invite`, { method: "POST", json: { language: lang } }))}>
                {t("Invite to an AI interview")}</button>
            </div>
          ) : <p className="muted">{t("Only a recruiter can send an invitation.")}</p>}
        </div>
      )}

      {iv && (
        <>
          {iv.score && (
            <div className="rounded-lg bg-slate-50 p-3 text-sm">
              <p>{t("CV score")}: <b>{Math.round(iv.score.cv_total)}</b> · {t("Interview score")}: <b>{Math.round(iv.score.interview_total)}</b> · {t("Final score")}: <b>{Math.round(iv.score.total)}</b>
                {iv.score.weight != null && <> ({t("interview weight")} {Math.round(iv.score.weight * 100)}%, {t("maximum 20%")})</>}</p>
              <p className="muted">{t("The interview can only add credit to what the CV shows; it never lowers it, and it never rejects anyone.")}</p>
            </div>
          )}
          <p className="text-xs text-slate-400">
            {t("Questions")}: {iv.question_source === "llm" ? t("written by the AI from the job's gaps") : t("from templates based on the job's gaps")} · {t("language")}: {iv.language.toUpperCase()} · {t("invited")} {new Date(iv.invited_at).toLocaleString(locale)}
            {iv.consent_training ? ` · ${t("the candidate agreed that your ratings may improve the model")}` : ""}
          </p>
          <ol className="space-y-4">
            {iv.questions.map((q: any) => <Question key={q.id} q={q} busy={busy} applicationId={applicationId} run={run} />)}
          </ol>
          {(iv.status === "completed" || iv.status === "evaluated") && (
            <button className="btn-secondary" disabled={busy} onClick={() => run(() => api(`/applications/${applicationId}/interview/evaluate`, { method: "POST" }))}>{t("Re-run the evaluation")}</button>
          )}
        </>
      )}
    </section>
  );
}

function Question({ q, busy, applicationId, run }: { q: any; busy: boolean; applicationId: string; run: (fn: () => Promise<any>) => Promise<void> }) {
  const { t } = useApp();
  const e = q.evaluation;
  const ai = e ? Math.round(((e.correctness + e.completeness + e.depth) / 3) * 10) / 10 : null;
  const [rating, setRating] = useState<string>(e?.recruiter_rating != null ? String(e.recruiter_rating) : "");
  const [comment, setComment] = useState<string>(e?.recruiter_comment || "");
  const rate = (value: number) => run(() => api(`/applications/${applicationId}/interview/answers/${q.answer.id}/rating`, { method: "POST", json: { rating: value, comment } }));

  return (
    <li className="space-y-2 border-t border-slate-100 pt-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{q.ordinal}. {q.text}</span>
      </div>
      {q.kind === "gap" && <p className="muted">{t("About")}: {q.target}{q.cv_state ? ` · ${t(CV_STATE[q.cv_state] || q.cv_state)}` : ""}</p>}
      {!q.answer || !q.answer.text ? <p className="muted">{t("No answer.")}</p> : (
        <div className="space-y-2">
          {q.answer.input_mode === "voice" && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="chip bg-violet-50 text-violet-700">🎙️ {t("Spoken answer")}{q.answer.seconds ? ` · ${Math.round(q.answer.seconds)} s` : ""}</span>
              {q.answer.audio
                ? <audio controls preload="none" className="h-9 max-w-full" src={`/api/applications/${applicationId}/interview/answers/${q.answer.id}/audio`} />
                : <span className="text-xs text-slate-500">{t("Recording hidden while anonymous screening is on.")}</span>}
            </div>
          )}
          <blockquote className="whitespace-pre-wrap border-s-2 border-slate-300 ps-3 text-slate-700">{q.answer.text}</blockquote>
          {q.answer.input_mode === "voice" && <p className="text-xs text-slate-400">{t("Transcript (the candidate could correct transcription mistakes).")}</p>}
        </div>
      )}
      {e && (
        <div className="space-y-2 rounded-lg bg-slate-50 p-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${LEVEL_CLS[e.level]}`}>{t(LEVEL_LABEL[e.level] || e.level)}</span>
            {e.practical && <span className="chip">{t("Describes practical experience")}</span>}
            {e.needs_review && <span className="chip bg-amber-100 text-amber-900">{t("Please review")}</span>}
            <span className="muted">{e.source === "llm" ? t("Rated by the AI (rubric)") : t("Rated by simple rules (the AI was unavailable)")} · {t("confidence")} {Math.round(e.confidence * 100)}%</span>
          </div>
          <Bar label={t("Correctness")} value={e.correctness / 5} display={`${e.correctness}/5`} />
          <Bar label={t("Completeness")} value={e.completeness / 5} display={`${e.completeness}/5`} />
          <Bar label={t("Depth")} value={e.depth / 5} display={`${e.depth}/5`} />
          {e.flags.length > 0 && <p className="text-amber-800">{e.flags.map((f: string) => t(FLAG_LABEL[f] || f)).join(" · ")}</p>}
          {e.evidence.length > 0 && (
            <div><p className="font-medium">{t("Quotes checked in the answer")}</p>
              <ul className="space-y-1">{e.evidence.map((x: any, i: number) => (
                <li key={i} className="text-slate-600">{x.verified ? "✓" : "✗"} « {x.quote} »{x.note ? ` — ${x.note}` : ""}</li>))}</ul></div>
          )}
          {e.requirement_status && <p>{t("Effect on the score")}: <b>{t(ENGINE[e.requirement_status.status] || e.requirement_status.status)}</b> ({t("credit")} {Math.round((e.requirement_status.credit ?? 0) * 100)}%)</p>}
          {e.ml && <p className="text-slate-600">{t("Second opinion from the trained model")}: <b>{t(LEVEL_LABEL[e.ml.label] || e.ml.label)}</b> ({Math.round(e.ml.confidence * 100)}%, {e.ml.model_version})
            {e.ml.label !== e.level && <span className="text-amber-800"> · {t("differs from the AI rating")}</span>}</p>}
          <p className="text-xs text-slate-400">{e.model} · {e.prompt_version} · {e.rubric_version}</p>
          {q.answer && q.answer.text && (
            <div className="flex flex-wrap items-end gap-2 border-t border-slate-200 pt-2">
              <div><label className="label" htmlFor={`r_${q.id}`}>{t("Your rating (0–5)")}</label>
                <input id={`r_${q.id}`} type="number" min={0} max={5} step={0.5} className="input w-24" value={rating} onChange={(ev) => setRating(ev.target.value)} /></div>
              <div className="min-w-48 flex-1"><label className="label" htmlFor={`c_${q.id}`}>{t("Comment")}</label>
                <input id={`c_${q.id}`} className="input" maxLength={1000} value={comment} onChange={(ev) => setComment(ev.target.value)} /></div>
              <button className="btn-secondary" disabled={busy || rating === "" || Number.isNaN(Number(rating))} onClick={() => rate(Number(rating))}>{t("Save my rating")}</button>
              {ai !== null && <button className="btn-secondary" disabled={busy} onClick={() => { setRating(String(ai)); rate(ai); }}>{t("Confirm the AI rating")} ({ai})</button>}
            </div>
          )}
          {e.recruiter_rating != null && <p className="text-emerald-700">{t("Your rating")}: {e.recruiter_rating}/5 {t("counts instead of the AI rating.")}</p>}
        </div>
      )}
    </li>
  );
}
