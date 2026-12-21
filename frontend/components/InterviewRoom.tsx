"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useApp } from "./Providers";
import { Alert, Spinner } from "./ui";

type Q = { id: string; ordinal: number; text: string; answer: string; has_audio: boolean };
type View = {
  status: string; language: string; expires_at: string; job: { title: string; organization: string };
  consent_interview: boolean; consent_training: boolean; question: Q | null; index: number; ended_reason: string;
  voice_available: boolean; max_seconds: number; answered: number; total: number;
};
type Rec = "idle" | "recording" | "uploading";
const MAX = 4000;
const PING_MS = 20000;

function speak(text: string, lang: string) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = lang === "fr" ? "fr-FR" : "en-US";
  u.rate = 0.97;
  window.speechSynthesis.speak(u);
}

/** The candidate's interview, one question at a time. Questions are read aloud; the candidate answers by voice
 *  (recorded, transcribed, kept for the recruiter) or in writing. Leaving the page ends the interview.
 *  Used from the private tracking link and from the signed-in candidate space (only `base` and `back` differ). */
export default function InterviewRoom({ base, back }: { base: string; back: { href: string; label: string } }) {
  const { t, locale } = useApp();
  const [v, setV] = useState<View | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [agree, setAgree] = useState(false);
  const [train, setTrain] = useState(false);
  const [text, setText] = useState("");
  const [mode, setMode] = useState<"voice" | "text">("voice");
  const [rec, setRec] = useState<Rec>("idle");
  const [secs, setSecs] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const started = useRef<number>(0);
  const fail = (e: unknown) => setError(e instanceof ApiError ? t(String(e.detail)) : t("Something went wrong"));

  const show = useCallback((d: View) => {
    setV(d);
    setText(d.question?.answer || "");
    if (!d.voice_available) setMode("text");
  }, []);
  useEffect(() => { api<View>(base).then(show).catch(fail); }, [base]); // eslint-disable-line react-hooks/exhaustive-deps

  const live = v?.status === "started";
  // read each new question aloud
  useEffect(() => { if (live && v?.question) speak(v.question.text, v.language); }, [live, v?.question?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // presence: heartbeat while the page is open; leaving the page (close, reload, other site, other page of the app) ends it
  useEffect(() => {
    if (!live) return;
    const leave = () => { try { navigator.sendBeacon(`/api${base}/leave`); } catch { /* ignore */ } };
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    const ping = window.setInterval(() => { api(`${base}/ping`, { method: "POST" }).catch(() => undefined); }, PING_MS);
    window.addEventListener("beforeunload", warn);
    window.addEventListener("pagehide", leave);
    return () => {
      window.clearInterval(ping);
      window.removeEventListener("beforeunload", warn);
      window.removeEventListener("pagehide", leave);
      leave(); // navigating to another page of the site also ends the interview
      if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
    };
  }, [live, base]);

  // recording timer + hard stop at the limit
  useEffect(() => {
    if (rec !== "recording") return;
    const h = window.setInterval(() => {
      const s = Math.floor((Date.now() - started.current) / 1000);
      setSecs(s);
      if (v && s >= v.max_seconds) recorder.current?.stop();
    }, 250);
    return () => window.clearInterval(h);
  }, [rec, v]);

  const begin = async () => {
    setError(""); setBusy(true);
    try { show(await api<View>(`${base}/start`, { method: "POST", json: { consent_interview: true, consent_training: train } })); }
    catch (e) { fail(e); } finally { setBusy(false); }
  };

  const record = async () => {
    setError("");
    if (!v?.question) return;
    try {
      window.speechSynthesis?.cancel();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const type = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported?.(m)) || "";
      const mr = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
      chunks.current = [];
      mr.ondataavailable = (e) => { if (e.data.size) chunks.current.push(e.data); };
      mr.onstop = async () => {
        stream.getTracks().forEach((tr) => tr.stop());
        const blob = new Blob(chunks.current, { type: mr.mimeType || "audio/webm" });
        const seconds = (Date.now() - started.current) / 1000;
        setRec("uploading");
        try {
          const fd = new FormData();
          fd.set("question_id", v.question!.id);
          fd.set("seconds", String(Math.round(seconds * 10) / 10));
          fd.set("file", blob, `answer.${(mr.mimeType || "audio/webm").includes("ogg") ? "ogg" : (mr.mimeType || "").includes("mp4") ? "mp4" : "webm"}`);
          const r = await api<{ text: string }>(`${base}/voice`, { method: "POST", body: fd });
          setText(r.text);
          setV((cur) => cur && cur.question ? { ...cur, question: { ...cur.question, has_audio: true, answer: r.text } } : cur);
        } catch (e) { fail(e); } finally { setRec("idle"); }
      };
      recorder.current = mr;
      started.current = Date.now();
      setSecs(0);
      mr.start();
      setRec("recording");
    } catch {
      setError(t("We could not use your microphone. Allow it in the browser, or answer in writing."));
    }
  };

  const next = async () => {
    if (!v?.question) return;
    setError(""); setBusy(true);
    try { show(await api<View>(`${base}/next`, { method: "POST", json: { question_id: v.question.id, text } })); }
    catch (e) { fail(e); } finally { setBusy(false); }
  };
  const save = () => { if (v?.question) api(`${base}/answer`, { method: "POST", json: { question_id: v.question.id, text } }).catch(fail); };

  const backLink = <Link href={back.href} className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-ink">← {back.label}</Link>;
  if (!v) return error ? <div className="mx-auto max-w-2xl space-y-3">{backLink}<Alert>{error}</Alert></div> : <Spinner />;
  const done = v.status === "completed" || v.status === "evaluated";
  const last = v.index + 1 >= v.total;
  const pct = v.total ? Math.round((v.index / v.total) * 100) : 0;
  const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {!live && backLink}
      <header className="space-y-1">
        <p className="eyebrow">{t("AI interview")}</p>
        <h1 className="h1">{t("Interview")}</h1>
        <p className="text-sm text-slate-600">{v.job.title} · {v.job.organization}</p>
      </header>
      {error && <Alert>{error}</Alert>}
      {v.status === "expired" && <Alert kind="warning">{t("This interview link has expired")}</Alert>}

      {done && (
        <div className="card space-y-2 border-emerald-200 bg-emerald-50/60 text-center">
          <p className="text-lg font-semibold text-emerald-900">{v.ended_reason === "left" ? t("The interview has ended") : t("Your answers were sent")}</p>
          <p className="text-sm text-emerald-900/80">{v.ended_reason === "left"
            ? t("You left the interview page, so the interview ended. The answers you gave before leaving were sent to the recruiter.")
            : t("Thank you. The recruiter will read them; a person makes every decision.")}</p>
          <p className="text-xs text-emerald-900/70">{t("{n} of {m} questions answered", { n: v.answered, m: v.total })}</p>
        </div>
      )}

      {v.status === "invited" && (
        <div className="card space-y-5">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="panel"><p className="text-2xl font-semibold">{v.total}</p><p className="text-xs text-slate-500">{t("questions, one at a time")}</p></div>
            <div className="panel"><p className="text-2xl font-semibold">~{Math.max(5, v.total * 3)} min</p><p className="text-xs text-slate-500">{v.voice_available ? t("spoken answers") : t("written answers")}</p></div>
            <div className="panel"><p className="text-sm font-semibold">{new Date(v.expires_at).toLocaleDateString(locale)}</p><p className="text-xs text-slate-500">{t("deadline")}</p></div>
          </div>
          <div className="space-y-2 text-sm text-slate-700">
            <p className="h3">{t("How it works")}</p>
            <ul className="space-y-2">
              {v.voice_available && <li className="flex gap-2"><span>🎙️</span>{t("Each question is read aloud. Answer by speaking; your answer is transcribed and the recording is kept so the recruiter can listen to it. You can also type.")}</li>}
              <li className="flex gap-2"><span>➡️</span>{t("Questions come one at a time. Once you move to the next question you cannot go back.")}</li>
              <li className="flex gap-2 font-medium text-amber-900"><span>⚠️</span>{t("If you leave or reload this page, the interview ends and the answers you gave so far are sent.")}</li>
              <li className="flex gap-2"><span>✓</span>{t("A good interview can only add to your score. A weak or missing answer never lowers it.")}</li>
              <li className="flex gap-2"><span>✓</span>{t("An AI helps to rate your answers; the recruiter sees the ratings and your answers, and decides.")}</li>
            </ul>
          </div>
          <div className="space-y-3 border-t border-slate-100 pt-4">
            <label className="flex items-start gap-3 text-sm"><input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand-600" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
              <span>{v.voice_available
                ? t("I agree that my answers and voice recordings are processed by an AI and shown to the recruiter for this application.")
                : t("I agree that my answers are processed by an AI and shown to the recruiter for this application.")}</span></label>
            <label className="flex items-start gap-3 text-sm text-slate-600"><input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand-600" checked={train} onChange={(e) => setTrain(e.target.checked)} />
              <span>{t("Optional, separate: the recruiter's ratings of my answers may be used (without my name) to improve the rating model. I can say no and still take part.")}</span></label>
          </div>
          <div className="flex justify-end"><button className="btn-primary" disabled={!agree || busy} onClick={begin}>{t("Start the interview")} →</button></div>
        </div>
      )}

      {live && v.question && (
        <div className="space-y-4">
          <div className="flex items-center gap-3">
            <span className="text-sm font-medium text-ink">{t("Question {n} of {m}", { n: v.index + 1, m: v.total })}</span>
            <div className="h-1.5 flex-1 rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-brand-600 transition-all" style={{ width: `${pct}%` }} /></div>
          </div>

          <div className="card space-y-5">
            <div className="flex items-start gap-3">
              <p className="flex-1 text-lg font-medium leading-relaxed text-ink">{v.question.text}</p>
              <button className="btn-ghost btn-sm shrink-0" onClick={() => speak(v.question!.text, v.language)} title={t("Listen again")}>🔊 {t("Listen")}</button>
            </div>

            {v.voice_available && (
              <div className="inline-flex rounded-lg border border-slate-200 p-0.5 text-sm" role="tablist">
                {(["voice", "text"] as const).map((m) => (
                  <button key={m} role="tab" aria-selected={mode === m} disabled={rec !== "idle"} onClick={() => setMode(m)}
                          className={`rounded-md px-3 py-1.5 font-medium transition ${mode === m ? "bg-slate-900 text-white" : "text-slate-600 hover:text-ink"}`}>
                    {m === "voice" ? `🎙️ ${t("Speak")}` : `⌨️ ${t("Type")}`}
                  </button>
                ))}
              </div>
            )}

            {mode === "voice" && v.voice_available ? (
              <div className="space-y-4">
                <div className="flex flex-col items-center gap-3 rounded-xl bg-slate-50 py-8">
                  {rec === "recording" ? (
                    <>
                      <button onClick={() => recorder.current?.stop()} className="grid h-20 w-20 place-items-center rounded-full bg-red-600 text-white shadow-lg ring-8 ring-red-100 transition hover:bg-red-700" aria-label={t("Stop recording")}>
                        <span className="h-6 w-6 rounded-sm bg-white" />
                      </button>
                      <p className="text-sm font-medium text-red-700"><span className="me-1 inline-block h-2 w-2 animate-pulse rounded-full bg-red-600" />{t("Recording")} {mmss(secs)} / {mmss(v.max_seconds)}</p>
                      <p className="text-xs text-slate-500">{t("Click the button when you have finished your answer.")}</p>
                    </>
                  ) : rec === "uploading" ? (
                    <p className="py-6 text-sm text-slate-600">{t("Transcribing your answer…")}</p>
                  ) : (
                    <>
                      <button onClick={record} disabled={busy} className="grid h-20 w-20 place-items-center rounded-full bg-brand-600 text-3xl text-white shadow-lg ring-8 ring-brand-100 transition hover:bg-brand-700" aria-label={t("Start recording")}>🎙️</button>
                      <p className="text-sm font-medium text-ink">{v.question.has_audio ? t("Record again") : t("Click to answer out loud")}</p>
                    </>
                  )}
                </div>
                {(v.question.has_audio || text) && rec === "idle" && (
                  <div>
                    <label className="label" htmlFor="transcript">{t("Transcript of your answer")}</label>
                    <textarea id="transcript" className="input min-h-28" maxLength={MAX} value={text} onChange={(e) => setText(e.target.value)} onBlur={save} />
                    <p className="hint">{t("You can fix transcription mistakes here. The recruiter also hears your recording.")}</p>
                  </div>
                )}
              </div>
            ) : (
              <div>
                <label className="label" htmlFor="answer">{t("Your answer")}</label>
                <textarea id="answer" className="input min-h-40" maxLength={MAX} value={text} placeholder={t("Answer in your own words, with a concrete example: what you did, with which tools, and the result.")}
                          onChange={(e) => setText(e.target.value)} onBlur={save} />
                <p className="text-end text-xs text-slate-400">{text.length}/{MAX}</p>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
              <p className="text-xs text-slate-500">{t("You cannot come back to this question after you continue.")}</p>
              <button className="btn-primary" disabled={busy || rec !== "idle"} onClick={next}>
                {busy ? t("Saving…") : last ? (text.trim() ? t("Send and finish") : t("Skip and finish")) : (text.trim() ? t("Next question") : t("Skip this question"))} →
              </button>
            </div>
          </div>
          <p className="text-center text-xs font-medium text-amber-800">⚠️ {t("Do not leave or reload this page: the interview would end.")}</p>
        </div>
      )}
    </div>
  );
}
