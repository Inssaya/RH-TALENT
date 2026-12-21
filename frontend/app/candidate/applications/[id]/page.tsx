"use client";
import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/components/Providers";
import { useCandidate } from "@/components/CandidateContext";
import TrackingDetail, { Tracking } from "@/components/TrackingDetail";
import { PageHeader } from "@/components/layout";
import { Spinner, StatusChip } from "@/components/ui";

type Step = { kind: string; at: string };
type Detail = Tracking & {
  id: string; steps: Step[];
  interview: { status: string; invited_at: string; expires_at: string; completed_at: string | null; questions: number; answered: number } | null;
};
const STEP: Record<string, [string, string]> = {
  applied: ["Application sent", "bg-slate-400"],
  ai_interview_invited: ["Invited to the AI interview", "bg-violet-500"],
  ai_interview_sent: ["AI interview answers sent", "bg-violet-500"],
  interview: ["Recruiter wants to interview you", "bg-brand-600"],
  offer: ["Offer received", "bg-amber-500"],
  selected: ["Selected", "bg-emerald-600"],
  not_selected: ["Not selected", "bg-red-500"],
  withdrawn: ["You withdrew", "bg-slate-400"],
};
const IV_STATUS: Record<string, string> = {
  invited: "Waiting for you", started: "In progress", completed: "Sent, being rated", evaluated: "Sent and rated by the recruiter's tool", expired: "Expired",
};

export default function ApplicationDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { t, locale } = useApp();
  const { run } = useCandidate();
  const [d, setD] = useState<Detail | null>(null);
  const load = useCallback(() => api<Detail>(`/candidate/applications/${id}`).then(setD), [id]);
  useEffect(() => { load(); }, [load]);
  if (!d) return <Spinner />;
  const fmt = (iso: string) => new Date(iso).toLocaleDateString(locale, { day: "numeric", month: "short", year: "numeric" });
  const waiting = d.interview && ["invited", "started"].includes(d.interview.status);
  return (
    <div>
      <PageHeader back={{ href: "/candidate/applications", label: t("Applications") }} title={d.job.title}
                  subtitle={`${d.job.organization} · ${t("applied")} ${fmt(d.submitted_at)}`}
                  actions={<><StatusChip status={d.status} />{d.job.slug && <Link href={`/jobs/${d.job.slug}`} className="btn-secondary btn-sm">{t("View the job")}</Link>}</>} />
      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="space-y-6">
          {waiting && (
            <div className="card flex flex-wrap items-center justify-between gap-4 border-violet-200 bg-violet-50/70">
              <div><h2 className="h2">{t("An interview is waiting for you")}</h2>
                <p className="muted mt-0.5">{t("{n} questions · answer before {date}", { n: d.interview!.questions, date: fmt(d.interview!.expires_at) })}</p></div>
              <Link href={`/candidate/applications/${d.id}/interview`} className="btn-primary">{d.interview!.status === "started" ? t("Continue the interview") : t("Take the interview")}</Link>
            </div>
          )}
          <section className="card space-y-4">
            <h2 className="h2">{t("Where it stands")}</h2>
            <TrackingDetail data={d} onHumanReview={() => run(() => api(`/candidate/applications/${d.id}/human-review`, { method: "POST" })).then(load)} />
            {d.can_withdraw && (
              <div className="border-t border-slate-100 pt-4">
                <button className="btn-danger btn-sm" onClick={() => window.confirm(t("Withdraw this application?")) && run(() => api(`/candidate/applications/${d.id}/withdraw`, { method: "POST" })).then(load)}>{t("Withdraw my application")}</button>
              </div>
            )}
          </section>
          {d.interview && (
            <section className="card space-y-3">
              <h2 className="h2">{t("AI interview")}</h2>
              <dl className="grid gap-3 text-sm sm:grid-cols-3">
                <div className="panel"><dt className="text-xs text-slate-500">{t("Status")}</dt><dd className="font-medium">{t(IV_STATUS[d.interview.status] || d.interview.status)}</dd></div>
                <div className="panel"><dt className="text-xs text-slate-500">{t("Answered")}</dt><dd className="font-medium tabular-nums">{d.interview.answered} / {d.interview.questions}</dd></div>
                <div className="panel"><dt className="text-xs text-slate-500">{d.interview.completed_at ? t("Sent on") : t("Deadline")}</dt>
                  <dd className="font-medium">{fmt(d.interview.completed_at || d.interview.expires_at)}</dd></div>
              </dl>
              <p className="text-xs text-slate-500">{t("A good interview can only add to your score. A weak or missing answer never lowers it.")}</p>
            </section>
          )}
        </div>
        <aside className="card self-start">
          <h2 className="h3 mb-4">{t("Timeline")}</h2>
          <ol className="relative space-y-5 border-s border-slate-200 ps-5">
            {d.steps.map((s, i) => {
              const [label, dot] = STEP[s.kind] || [s.kind, "bg-slate-400"];
              return (
                <li key={i} className="relative">
                  <span className={`absolute -start-[26px] top-1 h-3 w-3 rounded-full ring-4 ring-white ${dot}`} />
                  <p className="text-sm font-medium text-ink">{t(label)}</p>
                  <p className="text-xs text-slate-500">{fmt(s.at)}</p>
                </li>
              );
            })}
          </ol>
        </aside>
      </div>
    </div>
  );
}
