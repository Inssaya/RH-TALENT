import Link from "next/link";
import { CONTRACT, REMOTE } from "@/lib/labels";
import { IconClock, IconExternal, IconMapPin } from "./icons";

export type PublicJob = {
  slug?: string; title: string; city: string; country: string; remote: string; contract_type: string;
  published_at: string | null; organization: { name: string; verified: boolean };
  match?: number; matched_skills?: string[]; applied?: boolean;
  // Set only for postings pulled in from elsewhere on the web (see backend/app/ai/external_jobs.py) --
  // never for this platform's own jobs. When present, the card links out instead of to /jobs/[slug].
  external_url?: string; source_name?: string;
};

function ago(iso: string | null, t: (k: string, v?: Record<string, string | number>) => string) {
  if (!iso) return "";
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  if (days <= 0) return t("Today");
  if (days === 1) return t("Yesterday");
  if (days < 30) return t("{n} days ago", { n: days });
  const months = Math.floor(days / 30);
  return months === 1 ? t("1 month ago") : t("{n} months ago", { n: months });
}

export default function JobCard({ job, t }: { job: PublicJob; t: (k: string, v?: Record<string, string | number>) => string }) {
  const isExternal = !!job.external_url;
  const place = [job.city, job.country].filter(Boolean).join(", ");
  const content = (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate font-semibold text-ink group-hover:text-brand-700">{job.title}</h3>
          <p className="mt-0.5 truncate text-sm text-slate-600">
            {job.organization.name || t("Company not stated")}
            {!isExternal && job.organization.verified && <span className="ms-1 text-emerald-600" title={t("Verified organization")}>✓</span>}
          </p>
        </div>
        {job.match !== undefined ? (
          <span className="shrink-0 rounded-md bg-brand-50 px-2 py-1 text-sm font-semibold tabular-nums text-brand-700">{Math.round(job.match)}%</span>
        ) : isExternal ? <IconExternal className="h-4 w-4 shrink-0 text-slate-400" /> : null}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        {place && <span className="chip"><IconMapPin className="h-3 w-3" />{place}</span>}
        {job.remote && <span className="chip">{t(REMOTE[job.remote] || job.remote)}</span>}
        {job.contract_type && <span className="chip">{t(CONTRACT[job.contract_type] || job.contract_type)}</span>}
        {job.applied && <span className="chip bg-emerald-50 text-emerald-700">{t("Applied")}</span>}
      </div>
      {job.matched_skills && job.matched_skills.length > 0 && (
        <p className="mt-2 line-clamp-1 text-xs text-slate-500">{t("Why this job")}: {job.matched_skills.join(" · ")}</p>
      )}
      <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-500">
        <span className="inline-flex items-center gap-1"><IconClock className="h-3 w-3" />{ago(job.published_at, t)}</span>
        {isExternal ? <span>{t("via")} {job.source_name}</span> : <span className="font-medium text-brand-700">{t("View job")} →</span>}
      </div>
    </>
  );
  const cls = "group card block p-4 transition hover:-translate-y-px hover:border-slate-300 hover:shadow-md";
  if (isExternal) {
    // No Apply flow, no detail page for these yet: the card opens the real posting in a new tab.
    return <a href={job.external_url} target="_blank" rel="noopener noreferrer" className={cls}>{content}</a>;
  }
  return <Link href={`/jobs/${job.slug}`} className={cls}>{content}</Link>;
}
