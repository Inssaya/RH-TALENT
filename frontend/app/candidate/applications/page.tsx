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
                <span className="flex items-center gap-3"><StatusChip status={a.status} />
                  <span className="text-slate-400 transition group-open:rotate-90">›</span></span>
              </summary>
              <div className="space-y-3 border-t border-slate-100 px-5 py-4">
                <TrackingDetail data={a} onHumanReview={() => run(() => api(`/candidate/applications/${a.id}/human-review`, { method: "POST" }))} />
                {a.can_withdraw && <button className="btn-danger" onClick={() => window.confirm(t("Withdraw this application?")) && run(() => api(`/candidate/applications/${a.id}/withdraw`, { method: "POST" }))}>{t("Withdraw my application")}</button>}
              </div>
            </details>))}
        </div>
      )}
    </div>
  );
}
