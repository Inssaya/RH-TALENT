"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { useApp } from "@/components/Providers";
import { useCandidate } from "@/components/CandidateContext";
import TrackingDetail from "@/components/TrackingDetail";
import { StatusChip } from "@/components/ui";
import { EmptyState, PageHeader } from "@/components/layout";

export default function CandidateApplications() {
  const { t } = useApp();
  const { apps, run } = useCandidate();
  return (
    <div>
      <PageHeader title={t("Applications")} subtitle={t("Follow each application, read its explanation, and ask for a human review at any time.")}
                  actions={<Link href="/jobs" className="btn-secondary">{t("Find jobs")}</Link>} />
      {apps.length === 0 ? (
        <EmptyState title={t("You have not applied to any job yet.")} body={t("When you apply, your applications and their status appear here.")}
                    action={<Link href="/jobs" className="btn-primary">{t("Browse jobs")}</Link>} />
      ) : (
        <div className="space-y-3">
          {apps.map((a) => (
            <details key={a.id} className="card group p-0">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 px-5 py-4">
                <span className="min-w-0"><span className="block truncate font-medium text-ink">{a.job.title}</span>
                  <span className="muted">{a.job.organization}</span></span>
                <span className="flex items-center gap-3">
                  {a.interview && ["invited", "started"].includes(a.interview.status) && <span className="chip bg-violet-100 text-violet-800">{t("Interview waiting")}</span>}
                  {a.interview && ["completed", "evaluated"].includes(a.interview.status) && <span className="chip">{t("Interview sent")}</span>}
                  <StatusChip status={a.status} />
                  <span className="text-slate-400 transition group-open:rotate-90">›</span></span>
              </summary>
              <div className="space-y-3 border-t border-slate-100 px-5 py-4">
                {a.interview && ["invited", "started"].includes(a.interview.status) && (
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-violet-200 bg-violet-50 px-4 py-3">
                    <p className="text-sm text-violet-900">{t("The recruiter invited you to a short written interview.")}</p>
                    <Link href={`/candidate/applications/${a.id}/interview`} className="btn-primary btn-sm">{a.interview.status === "started" ? t("Continue the interview") : t("Take the interview")}</Link>
                  </div>
                )}
                <TrackingDetail data={a} onHumanReview={() => run(() => api(`/candidate/applications/${a.id}/human-review`, { method: "POST" }))} />
                {a.can_withdraw && <button className="btn-danger" onClick={() => window.confirm(t("Withdraw this application?")) && run(() => api(`/candidate/applications/${a.id}/withdraw`, { method: "POST" }))}>{t("Withdraw my application")}</button>}
              </div>
            </details>))}
        </div>
      )}
    </div>
  );
}
