"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { useApp } from "@/components/Providers";
import { CandApp, FILTERS, countBy, useCandidate } from "@/components/CandidateContext";
import { EmptyState, PageHeader } from "@/components/layout";
import { StatusChip } from "@/components/ui";

function interviewChip(a: CandApp, t: (k: string) => string) {
  if (!a.interview) return null;
  if (["invited", "started"].includes(a.interview.status)) return <span className="chip bg-violet-100 text-violet-800">{t("AI interview waiting")}</span>;
  if (["completed", "evaluated"].includes(a.interview.status)) return <span className="chip">{t("AI interview sent")}</span>;
  if (a.interview.status === "expired") return <span className="chip">{t("AI interview expired")}</span>;
  return null;
}

function List() {
  const { t, locale } = useApp();
  const { apps } = useCandidate();
  const key = useSearchParams().get("filter") || "all";
  const filter = FILTERS.find((f) => f.key === key) || FILTERS[0];
  const shown = apps.filter(filter.test);
  return (
    <div>
      <PageHeader title={t("Applications")} subtitle={t("Every job you applied to, where it stands, and what happens next. Open one to see its full detail.")}
                  actions={<Link href="/jobs" className="btn-secondary">{t("Find jobs")}</Link>} />
      <nav className="mb-5 flex flex-wrap gap-2" aria-label={t("Filter")}>
        {FILTERS.map((f) => {
          const n = countBy(apps, f.key);
          const on = f.key === filter.key;
          return (
            <Link key={f.key} href={f.key === "all" ? "/candidate/applications" : `/candidate/applications?filter=${f.key}`}
                  className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm font-medium transition ${
                    on ? "border-brand-600 bg-brand-600 text-white" : "border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:text-ink"}`}>
              {t(f.label)}<span className={`rounded-full px-1.5 text-xs tabular-nums ${on ? "bg-white/20" : "bg-slate-100"}`}>{n}</span>
            </Link>
          );
        })}
      </nav>
      {apps.length === 0 ? (
        <EmptyState title={t("You have not applied to any job yet.")} body={t("When you apply, your applications and their status appear here.")}
                    action={<Link href="/jobs" className="btn-primary">{t("Browse jobs")}</Link>} />
      ) : shown.length === 0 ? (
        <EmptyState title={t("No application in this list.")} action={<Link href="/candidate/applications" className="btn-secondary">{t("Show all")}</Link>} />
      ) : (
        <div className="card-flat divide-y divide-slate-100">
          {shown.map((a) => (
            <Link key={a.id} href={`/candidate/applications/${a.id}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 transition hover:bg-slate-50">
              <span className="min-w-0">
                <span className="block truncate font-medium text-ink">{a.job.title}</span>
                <span className="text-sm text-slate-500">{a.job.organization} · {t("applied")} {new Date(a.submitted_at).toLocaleDateString(locale)}</span>
              </span>
              <span className="flex flex-wrap items-center gap-2">{interviewChip(a, t)}<StatusChip status={a.status} /><span className="text-slate-400">›</span></span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

export default function CandidateApplications() {
  return <Suspense><List /></Suspense>;
}
