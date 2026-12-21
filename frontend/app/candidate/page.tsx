"use client";
import Link from "next/link";
import { useApp } from "@/components/Providers";
import { countBy, useCandidate } from "@/components/CandidateContext";
import JobCard from "@/components/JobCard";
import { EmptyState, PageHeader, Section } from "@/components/layout";
import { Bar, STATUS_LABEL } from "@/components/ui";

// Candidate-facing status buckets (see backend services.candidate_status), in the order they appear
// in the breakdown below. "accepted"/"rejected" above are just the retained/not_retained counts.
const STATUS_ORDER = ["in_review", "interview", "offer", "retained", "not_retained", "withdrawn"];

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
  const { t, user } = useApp();
  const { profile, stats, recs, apps } = useCandidate();
  const waiting = apps.filter((a) => a.interview && ["invited", "started"].includes(a.interview.status));
  const first = (user?.full_name || "").split(" ")[0];
  return (
    <div className="space-y-8">
      <PageHeader title={first ? t("Welcome back, {name}", { name: first }) : t("Overview")}
                  subtitle={t("Your applications, your activity and the jobs that fit your profile.")}
                  actions={<Link href="/jobs" className="btn-primary">{t("Find jobs")}</Link>} />
      {waiting.length > 0 && (
        <div className="card flex flex-wrap items-center justify-between gap-4 border-violet-200 bg-violet-50/70">
          <div><h2 className="h2">{t("An interview is waiting for you")}</h2>
            <p className="muted mt-0.5">{waiting[0].job.title} · {waiting[0].job.organization}{waiting.length > 1 ? ` (+${waiting.length - 1})` : ""}</p></div>
          <Link href={`/candidate/applications/${waiting[0].id}/interview`} className="btn-primary">{t("Take the interview")}</Link>
        </div>
      )}
      {!profile.exists && (
        <div className="card flex flex-wrap items-center justify-between gap-4 border-brand-100 bg-brand-50/60">
          <div><h2 className="h2">{t("Start with your CV")}</h2>
            <p className="muted mt-0.5">{t("Upload your CV to build your profile and get job recommendations.")}</p></div>
          <Link href="/candidate/profile" className="btn-primary">{t("Upload my CV")}</Link>
        </div>
      )}
      {stats && (
        <Section title={t("My applications at a glance")} description={t("Click a number to see those applications.")}>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {([["all", "Applications"], ["interviews", "Interviews"], ["offers", "Offers"], ["selected", "Selected"], ["not_selected", "Not selected"]] as const).map(([k, label]) => (
              <Link key={k} href={`/candidate/applications?filter=${k}`} className="card group transition hover:-translate-y-px hover:border-slate-300 hover:shadow-md">
                <p className="text-xs font-medium text-slate-500">{t(label)}</p>
                <p className="mt-1 text-2xl font-semibold tabular-nums text-ink group-hover:text-brand-700">{countBy(apps, k)}</p>
              </Link>
            ))}
          </div>
          {stats.total > 0 && (
            <div className="card grid gap-6 sm:grid-cols-[1fr_auto] sm:items-center">
              <div className="space-y-2">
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
        </Section>
      )}
      <Section title={t("Recommended for you")}
               description={t("Sorted by relevance to your profile. No job is hidden: the full list is one click away.")}
               actions={<Link href="/jobs" className="link text-sm">{t("See all jobs")} →</Link>}>
        {!profile.exists ? <EmptyState title={t("No recommendations yet")} body={t("Upload your CV to get recommendations.")}
                                       action={<Link href="/candidate/profile" className="btn-secondary">{t("Upload my CV")}</Link>} />
          : recs.length === 0 ? <EmptyState title={t("No recommendation yet")} body={t("Check back when new jobs are published.")} />
          : <div className="grid gap-3 md:grid-cols-2">{recs.map((j) => <JobCard key={j.slug} job={j} t={t} />)}</div>}
      </Section>
    </div>
  );
}
