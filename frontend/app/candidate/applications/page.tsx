"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { useApp } from "@/components/Providers";
import { useCandidate } from "@/components/CandidateContext";
import TrackingDetail from "@/components/TrackingDetail";
import { StatusChip } from "@/components/ui";

export default function CandidateApplications() {
  const { t } = useApp();
  const { apps, run } = useCandidate();
  return (
    <section className="space-y-3">
      <div className="flex items-end justify-between">
        <h2 className="h2">{t("My applications")}</h2>
        <Link href="/jobs" className="text-sm font-medium text-brand-700 hover:underline">{t("Find jobs")} →</Link>
      </div>
      {apps.length === 0 && (
        <div className="card space-y-2"><p className="muted">{t("You have not applied to any job yet.")}</p>
          <Link href="/jobs" className="btn-primary inline-block">{t("Browse jobs")}</Link></div>
      )}
      {apps.map((a) => (
        <details key={a.id} className="card">
          <summary className="flex cursor-pointer items-center justify-between gap-3">
            <span><span className="font-medium">{a.job.title}</span> <span className="muted">{a.job.organization}</span></span><StatusChip status={a.status} /></summary>
          <div className="mt-3 space-y-3">
            <TrackingDetail data={a} onHumanReview={() => run(() => api(`/candidate/applications/${a.id}/human-review`, { method: "POST" }))} />
            {a.can_withdraw && <button className="btn-secondary" onClick={() => window.confirm(t("Withdraw this application?")) && run(() => api(`/candidate/applications/${a.id}/withdraw`, { method: "POST" }))}>{t("Withdraw my application")}</button>}
          </div>
        </details>))}
    </section>
  );
}
