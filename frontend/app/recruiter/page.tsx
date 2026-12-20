"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/components/Providers";
import { Spinner, StatusChip, useGuard } from "@/components/ui";
import { PageHeader, Stat } from "@/components/layout";
import Assistant from "@/components/Assistant";
import { Job } from "@/lib/types";

export default function Recruiter() {
  const { t, locale } = useApp();
  const user = useGuard("recruiter");
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [stats, setStats] = useState<{ applications: number; average_score: number | null; jobs: Record<string, number> } | null>(null);
  useEffect(() => {
    if (!user) return;
    api<Job[]>("/jobs").then(setJobs);
    api("/org/analytics").then(setStats);
  }, [user]);
  if (!user || !jobs) return <Spinner />;
  return (
    <div className="space-y-6">
      <PageHeader eyebrow={user.organization?.name} title={t("Job posts")} subtitle={t("Your jobs, their applications and the AI shortlist of each one.")}
        actions={<><Link href="/recruiter/applications" className="btn-secondary">{t("All applications")}</Link><Link href="/recruiter/jobs/new" className="btn-primary">+ {t("New job post")}</Link></>} />
      {stats && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Stat label={t("Published jobs")} value={stats.jobs.published || 0} />
          <Stat label={t("Applications received")} value={stats.applications} />
          <Stat label={t("Average score")} value={stats.average_score ?? "—"} />
        </div>
      )}
      {jobs.length === 0 ? (
        <div className="card text-center"><p className="muted">{t("No job post yet. Create your first one in a few minutes.")}</p></div>
      ) : (
        <div className="card-flat overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50/70"><tr>
              <th className="th">{t("Job")}</th><th className="th">{t("Status")}</th>
              <th className="th">{t("Applications")}</th><th className="th">{t("Shortlist")}</th>
              <th className="th">{t("Created")}</th></tr></thead>
            <tbody>{jobs.map((j) => (
              <tr key={j.id} className="border-t border-slate-100 hover:bg-slate-50/60">
                <td className="td"><Link href={`/recruiter/jobs/${j.id}`} className="font-medium text-brand-700 hover:underline">{j.title || t("Untitled")}</Link>
                  <div className="muted">{[j.city, j.country].filter(Boolean).join(", ")}</div></td>
                <td className="td"><StatusChip status={j.status} /></td>
                <td className="td tabular-nums">{j.applications}</td>
                <td className="td">{j.policy.mode === "THRESHOLD" ? `≥ ${j.policy.threshold}` : `Top ${j.policy.n}`}</td>
                <td className="td text-slate-500">{new Date(j.created_at).toLocaleDateString(locale)}</td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
      <Assistant />
    </div>
  );
}
