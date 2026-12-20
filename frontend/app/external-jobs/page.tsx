import type { Metadata } from "next";
import Link from "next/link";
import JobCard, { PublicJob } from "@/components/JobCard";
import SearchBox from "@/components/SearchBox";
import { EmptyState, PageHeader } from "@/components/layout";
import { serverApi } from "@/lib/api";
import { getT } from "@/lib/locale";

export const metadata: Metadata = { title: "External jobs" };

// A separate section on purpose: these postings were found on other websites. They are never mixed into
// TalentMatch's own jobs, never scored, and you apply on the original site (the card opens it in a new tab).
export default async function ExternalJobs({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const { t } = await getT();
  const qs = new URLSearchParams(Object.entries(sp).filter(([, v]) => v) as [string, string][]);
  const data = await serverApi<{ total: number; page: number; items: PublicJob[] }>(`/public/external-jobs?${qs}`, 15);
  const page = Number(sp.page || 1);
  const link = (p: number) => `/external-jobs?${new URLSearchParams({ ...Object.fromEntries(qs), page: String(p) })}`;
  const filtered = !!(sp.q || sp.city);
  return (
    <div className="space-y-6">
      <PageHeader eyebrow={t("From other websites")} title={t("External jobs")}
        subtitle={t("Jobs we found on other websites. You apply on the original site, not on TalentMatch, and these are not scored by our AI.")}
        actions={<Link href="/jobs" className="btn-secondary">{t("TalentMatch jobs")}</Link>} />
      <SearchBox scope="external" />
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-6">
        <h2 className="h2">{filtered ? t("{n} external job(s) for your search", { n: data?.total ?? 0 }) : t("Latest external jobs")}</h2>
        {filtered ? <Link className="link text-sm" href="/external-jobs">{t("Clear search")}</Link>
          : <span className="text-sm text-slate-500">{t("{n} external job(s)", { n: data?.total ?? 0 })}</span>}
      </div>
      {data && data.items.length > 0 ? (
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">{data.items.map((j) => <JobCard key={j.external_url} job={j} t={t} />)}</div>
      ) : <EmptyState title={t("No external job matches your search.")} body={t("Try other words or another city.")} />}
      {(page > 1 || (data && data.total > page * 20)) && (
        <nav className="flex items-center justify-between" aria-label={t("Pages")}>
          {page > 1 ? <Link className="btn-secondary" href={link(page - 1)}>← {t("Previous")}</Link> : <span />}
          <span className="text-sm text-slate-500">{t("Page {n}", { n: page })}</span>
          {data && data.total > page * 20 ? <Link className="btn-secondary" href={link(page + 1)}>{t("Next")} →</Link> : <span />}
        </nav>
      )}
    </div>
  );
}
