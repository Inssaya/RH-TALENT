import type { Metadata } from "next";
import Link from "next/link";
import JobCard, { PublicJob } from "@/components/JobCard";
import SearchBox from "@/components/SearchBox";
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
      <div>
        <h1 className="h1">{t("External jobs")}</h1>
        <p className="muted mt-1">
          {t("Jobs we found on other websites. You apply on the original site, not on TalentMatch, and these are not scored by our AI.")}{" "}
          <Link className="underline" href="/jobs">{t("See TalentMatch jobs")}</Link>
        </p>
      </div>
      <SearchBox scope="external" />
      <p className="muted">
        {filtered ? t("{n} external job(s) for your search", { n: data?.total ?? 0 }) : t("{n} external job(s)", { n: data?.total ?? 0 })}
        {filtered && <> · <Link className="underline" href="/external-jobs">{t("Clear search")}</Link></>}
      </p>
      <div className="grid gap-3 sm:grid-cols-2">{data?.items.map((j) => <JobCard key={j.external_url} job={j} t={t} />)}</div>
      <div className="flex justify-between">
        {page > 1 ? <Link className="btn-secondary" href={link(page - 1)}>← {t("Previous")}</Link> : <span />}
        {data && data.total > page * 20 ? <Link className="btn-secondary" href={link(page + 1)}>{t("Next")} →</Link> : <span />}
      </div>
    </div>
  );
}
