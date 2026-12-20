import type { Metadata } from "next";
import Link from "next/link";
import JobCard, { PublicJob } from "@/components/JobCard";
import { EmptyState, PageHeader } from "@/components/layout";
import { serverApi } from "@/lib/api";
import { CONTRACT, REMOTE } from "@/lib/labels";
import { getT } from "@/lib/locale";

export const metadata: Metadata = { title: "Jobs" };

export default async function Jobs({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const { t } = await getT();
  // Mirrors the backend: mode=ai only does anything when there's a query to embed.
  const isAi = sp.mode === "ai" && !!sp.q?.trim();
  const qs = new URLSearchParams(Object.entries(sp).filter(([, v]) => v) as [string, string][]);
  const data = await serverApi<{ total: number; page: number; items: PublicJob[] }>(`/public/jobs?${qs}`, 15);
  const page = Number(sp.page || 1);
  const link = (p: number) => `/jobs?${new URLSearchParams({ ...Object.fromEntries(qs), page: String(p) })}`;
  const total = data?.total ?? 0;
  const filtered = !!(sp.q || sp.city || sp.remote || sp.contract || sp.sector);
  return (
    <div>
      <PageHeader
        eyebrow={isAi ? t("AI search") : undefined}
        title={isAi ? t('Matches for "{q}"', { q: sp.q as string }) : t("TalentMatch jobs")}
        subtitle={isAi ? t("Ranked by meaning, not just keywords. Results below the relevance threshold are not shown.")
          : t("Jobs published by companies on TalentMatch. You apply here and get an explained result.")}
        actions={<Link href="/external-jobs" className="btn-secondary">{t("External jobs")}</Link>} />

      <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
        <aside className="lg:sticky lg:top-24 lg:self-start">
          <form className="card space-y-4" role="search">
            {isAi ? (
              <>
                <input type="hidden" name="mode" value="ai" />
                <div><label className="label" htmlFor="q">{t("Describe what you're looking for")}</label>
                  <textarea id="q" name="q" rows={3} defaultValue={sp.q} className="input" placeholder={t("e.g. remote React job, or data engineering job in Casablanca…")} /></div>
                <button className="btn-primary w-full">{t("Search")}</button>
                <Link className="link block text-center text-sm" href={`/jobs?${new URLSearchParams({ q: sp.q || "" })}`}>{t("Use filters instead")}</Link>
              </>
            ) : (
              <>
                {sp.sector ? <input type="hidden" name="sector" value={sp.sector} /> : null}
                <div><label className="label" htmlFor="q">{t("Keywords")}</label><input id="q" name="q" defaultValue={sp.q} className="input" placeholder={t("Title, skill or company")} /></div>
                <div><label className="label" htmlFor="city">{t("City")}</label><input id="city" name="city" defaultValue={sp.city} className="input" placeholder={t("e.g. Rabat")} /></div>
                <div>
                  <label className="label" htmlFor="remote">{t("Work mode")}</label>
                  <select id="remote" name="remote" defaultValue={sp.remote || ""} className="input">
                    <option value="">{t("All")}</option>
                    {Object.entries(REMOTE).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}
                  </select>
                </div>
                <div>
                  <label className="label" htmlFor="contract">{t("Contract")}</label>
                  <select id="contract" name="contract" defaultValue={sp.contract || ""} className="input">
                    <option value="">{t("All")}</option>
                    {Object.entries(CONTRACT).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}
                  </select>
                </div>
                <button className="btn-primary w-full">{t("Apply filters")}</button>
                {filtered && <Link href="/jobs" className="btn-ghost w-full">{t("Clear filters")}</Link>}
              </>
            )}
          </form>
        </aside>

        <section className="space-y-4">
          <p className="text-sm text-slate-600">
            {isAi ? t("{n} AI-matched job(s)", { n: total }) : t("{n} job(s)", { n: total })}
            {sp.sector && <> · <span className="chip">{sp.sector}</span></>}
          </p>
          {data && data.items.length > 0 ? (
            <div className="grid gap-3 md:grid-cols-2">{data.items.map((j) => <JobCard key={j.slug} job={j} t={t} />)}</div>
          ) : (
            <EmptyState title={t("No job matches your search.")} body={t("Try other words, remove a filter, or look at external jobs.")}
                        action={<Link href="/jobs" className="btn-secondary">{t("See all jobs")}</Link>} />
          )}
          {!isAi && (page > 1 || total > page * 20) && (
            <nav className="flex items-center justify-between pt-2" aria-label={t("Pages")}>
              {page > 1 ? <Link className="btn-secondary" href={link(page - 1)}>← {t("Previous")}</Link> : <span />}
              <span className="text-sm text-slate-500">{t("Page {n}", { n: page })}</span>
              {total > page * 20 ? <Link className="btn-secondary" href={link(page + 1)}>{t("Next")} →</Link> : <span />}
            </nav>
          )}
        </section>
      </div>
    </div>
  );
}
