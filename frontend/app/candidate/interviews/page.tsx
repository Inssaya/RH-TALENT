"use client";
import Link from "next/link";
import { useApp } from "@/components/Providers";
import { useCandidate } from "@/components/CandidateContext";
import { EmptyState, PageHeader } from "@/components/layout";

const LABEL: Record<string, [string, string]> = {
  invited: ["Waiting for you", "bg-violet-100 text-violet-800"], started: ["In progress", "bg-amber-100 text-amber-900"],
  completed: ["Sent", "bg-emerald-100 text-emerald-800"], evaluated: ["Sent", "bg-emerald-100 text-emerald-800"],
  expired: ["Expired", "bg-slate-200 text-slate-600"],
};

/** Every AI interview of the candidate, in one place, with the button to start it. No e-mail link needed. */
export default function CandidateInterviews() {
  const { t, locale } = useApp();
  const { apps } = useCandidate();
  const ivs = apps.filter((a) => a.interview);
  const open = ivs.filter((a) => ["invited", "started"].includes(a.interview!.status));
  const fmt = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString(locale, { day: "numeric", month: "short" }) : "");
  return (
    <div>
      <PageHeader title={t("Interviews")} subtitle={t("Interviews recruiters invited you to. Start one when you are ready: questions are read aloud and you answer by voice or in writing.")} />
      {ivs.length === 0 ? (
        <EmptyState title={t("No interview yet")} body={t("When a recruiter invites you to an interview, it appears here.")} />
      ) : (
        <div className="space-y-3">
          {open.length > 0 && <p className="text-sm font-medium text-ink">{t("{n} interview(s) waiting for you", { n: open.length })}</p>}
          {ivs.map((a) => {
            const st = a.interview!.status;
            const [label, cls] = LABEL[st] || [st, "bg-slate-100"];
            const live = st === "invited" || st === "started";
            return (
              <div key={a.id} className={`card flex flex-wrap items-center justify-between gap-4 ${live ? "border-violet-200" : ""}`}>
                <div className="min-w-0">
                  <p className="truncate font-medium text-ink">{a.job.title}</p>
                  <p className="text-sm text-slate-500">{a.job.organization}{live && a.interview!.expires_at ? ` · ${t("answer before")} ${fmt(a.interview!.expires_at)}` : ""}</p>
                </div>
                <div className="flex items-center gap-3">
                  <span className={`chip ${cls}`}>{t(label)}</span>
                  {live ? (
                    <Link href={`/candidate/applications/${a.id}/interview`} className="btn-primary">{st === "started" ? t("Continue") : t("Start the interview")}</Link>
                  ) : (
                    <Link href={`/candidate/applications/${a.id}`} className="btn-secondary">{t("Details")}</Link>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
