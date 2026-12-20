"use client";
import Link from "next/link";
import { useApp } from "@/components/Providers";
import { useCandidate } from "@/components/CandidateContext";
import JobCard from "@/components/JobCard";
import { Bar, STATUS_LABEL } from "@/components/ui";

// Candidate-facing status buckets (see backend services.candidate_status), in the order they appear
// in the breakdown below. "accepted"/"rejected" above are just the retained/not_retained counts.
const STATUS_ORDER = ["in_review", "interview", "retained", "not_retained", "withdrawn"];

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-center">
      <div className="text-2xl font-semibold tabular-nums text-slate-900">{value}</div>
      <div className="text-xs text-slate-600">{label}</div>
    </div>
  );
}

// Zero-dependency inline SVG sparkline for the month-over-month trend (no charting library).
function Sparkline({ data }: { data: { month: string; count: number }[] }) {
  const max = Math.max(1, ...data.map((d) => d.count));
  const w = 220, h = 44, pad = 4, step = data.length > 1 ? (w - pad * 2) / (data.length - 1) : 0;
  const y = (v: number) => h - pad - (v / max) * (h - pad * 2);
  const pts = data.map((d, i) => `${pad + i * step},${y(d.count)}`).join(" ");
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Applications per month" className="text-brand-600">
      <polyline points={pts} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
      {data.map((d, i) => <circle key={d.month} cx={pad + i * step} cy={y(d.count)} r={2.5} fill="currentColor" />)}
    </svg>
  );
}

export default function CandidateOverview() {
  const { t } = useApp();
  const { profile, stats, recs } = useCandidate();
  return (
    <div className="space-y-6">
      {!profile.exists && (
        <section className="card flex flex-wrap items-center justify-between gap-3">
          <div><h2 className="h2">{t("Start with your CV")}</h2>
            <p className="muted">{t("Upload your CV to build your profile and get job recommendations.")}</p></div>
          <Link href="/candidate/profile" className="btn-primary">{t("Upload my CV")}</Link>
        </section>
      )}
      {stats && (
        <section className="card space-y-4">
          <h2 className="h2">{t("My activity")}</h2>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label={t("Total applications")} value={stats.total} />
            <StatCard label={t("This month")} value={stats.this_month} />
            <StatCard label={t("Accepted")} value={stats.accepted} />
            <StatCard label={t("Rejected")} value={stats.rejected} />
          </div>
          {stats.total > 0 && (
            <div className="grid gap-4 sm:grid-cols-[1fr_auto] sm:items-center">
              <div className="space-y-1.5">
                {STATUS_ORDER.filter((k) => stats.by_status[k]).map((k) => (
                  <Bar key={k} label={t(STATUS_LABEL[k] || k)} value={(stats.by_status[k] || 0) / stats.total}
                       display={String(stats.by_status[k] || 0)} />
                ))}
              </div>
              <div className="flex flex-col items-center gap-1">
                <Sparkline data={stats.by_month} />
                <span className="text-xs text-slate-500">{t("Applications per month")}</span>
              </div>
            </div>
          )}
        </section>
      )}
      <section className="space-y-3">
        <div className="flex items-end justify-between">
          <h2 className="h2">{t("For you")}</h2>
          <span className="flex gap-4 text-sm font-medium">
            <Link href="/external-jobs" className="text-slate-500 underline">{t("External jobs")}</Link>
            <Link href="/jobs" className="text-brand-700 hover:underline">{t("See all jobs")} →</Link>
          </span>
        </div>
        <p className="muted">{t("Sorted by relevance to your profile. No job is hidden: the full list is one click away.")}</p>
        {!profile.exists ? <div className="card muted">{t("Upload your CV to get recommendations.")}</div>
          : recs.length === 0 ? <div className="card muted">{t("No recommendation yet. Check back when new jobs are published.")}</div>
          : <div className="grid gap-3 sm:grid-cols-2">{recs.map((j) => <JobCard key={j.slug} job={j} t={t} />)}</div>}
      </section>
    </div>
  );
}
