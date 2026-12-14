import type { Metadata } from "next";
import Link from "next/link";
import JobCard, { PublicJob } from "@/components/JobCard";
import { serverApi } from "@/lib/api";
import { CONTRACT, REMOTE } from "@/lib/labels";
import { getT } from "@/lib/locale";

export const metadata: Metadata = { title: "Jobs" };

export default async function Jobs({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const { t } = await getT();
  // Mirrors the backend's own condition for taking the AI (semantic) path in
  // routers/public.py::search() — mode=ai only does anything when there's a query to embed;
  // otherwise it silently behaves like a plain listing, so the UI should too.
  const isAi = sp.mode === "ai" && !!sp.q?.trim();
  const qs = new URLSearchParams(Object.entries(sp).filter(([, v]) => v) as [string, string][]);
  const data = await serverApi<{ total: number; page: number; items: PublicJob[] }>(`/public/jobs?${qs}`, 15);
  const page = Number(sp.page || 1);
  const link = (p: number) => `/jobs?${new URLSearchParams({ ...Object.fromEntries(qs), page: String(p) })}`;
  return (
    <div className="space-y-6">
      {isAi ? (
        <div>
          <p className="text-sm font-medium text-slate-500">{t("AI search")}</p>
          <h1 className="h1">{t('AI matches for: "{q}"', { q: sp.q as string })}</h1>
        </div>
      ) : (
        <h1 className="h1">{t("Jobs")}</h1>
      )}

      {isAi ? (
        <form className="card space-y-3" role="search">
          <input type="hidden" name="mode" value="ai" />
          <div>
            <label className="label" htmlFor="q">{t("Describe what you're looking for")}</label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <input id="q" name="q" defaultValue={sp.q} className="input flex-1"
                     placeholder={t('e.g. remote React job, or data engineering job in Casablanca…')} />
              <button className="btn-primary">{t("Search")}</button>
            </div>
          </div>
        </form>
      ) : (
        <form className="card grid gap-3 sm:grid-cols-[2fr_1fr_1fr_1fr_auto]" role="search">
          {sp.sector ? <input type="hidden" name="sector" value={sp.sector} /> : null}
          <div><label className="label" htmlFor="q">{t("Keywords")}</label><input id="q" name="q" defaultValue={sp.q} className="input" /></div>
          <div><label className="label" htmlFor="city">{t("City")}</label><input id="city" name="city" defaultValue={sp.city} className="input" /></div>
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
          <button className="btn-primary self-end">{t("Search")}</button>
        </form>
      )}

      {isAi ? (
        <p className="muted">
          {t("{n} AI-matched job(s) for your search", { n: data?.total ?? 0 })} ·{" "}
          <Link className="underline" href={`/jobs?${new URLSearchParams({ q: (sp.q as string) || "" })}`}>
            {t("Use Filters search instead")}
          </Link>
        </p>
      ) : (
        <p className="muted">{t("{n} job(s)", { n: data?.total ?? 0 })}</p>
      )}

      <div className="grid gap-3 sm:grid-cols-2">{data?.items.map((j) => <JobCard key={j.slug} job={j} t={t} />)}</div>
      <div className="flex justify-between">
        {!isAi && page > 1 ? <Link className="btn-secondary" href={link(page - 1)}>← {t("Previous")}</Link> : <span />}
        {!isAi && data && data.total > page * 20 ? <Link className="btn-secondary" href={link(page + 1)}>{t("Next")} →</Link> : <span />}
      </div>
    </div>
  );
}
