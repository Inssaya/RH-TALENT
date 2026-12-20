import type { Metadata } from "next";
import Link from "next/link";
import { serverApi } from "@/lib/api";
import { getT } from "@/lib/locale";
import { EmptyState, PageHeader } from "@/components/layout";

export const metadata: Metadata = { title: "Companies" };

type Org = { name: string; slug: string; sector: string; city: string; country: string; verified: boolean; open_jobs: number };

export default async function Companies({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const { t } = await getT();
  const orgs = (await serverApi<Org[]>(`/public/organizations?${new URLSearchParams(sp.q ? { q: sp.q } : {})}`, 30)) || [];
  return (
    <div className="space-y-6">
      <PageHeader title={t("Companies")} subtitle={t("Organizations hiring on TalentMatch right now.")} />
      <form className="card flex flex-col gap-2 sm:flex-row" role="search">
        <label className="sr-only" htmlFor="q">{t("Search companies")}</label>
        <input id="q" name="q" defaultValue={sp.q} className="input flex-1" placeholder={t("Company name, sector or city")} />
        <button className="btn-primary">{t("Search")}</button>
      </form>
      <p className="muted">{t("{n} company(ies) with open jobs", { n: orgs.length })}</p>
      {orgs.length === 0 ? (
        <EmptyState title={t("No company matches your search.")} />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {orgs.map((o) => (
            <Link key={o.slug} href={`/companies/${o.slug}`} className="group card block transition hover:-translate-y-px hover:border-slate-300 hover:shadow-md">
              <h2 className="font-semibold text-ink group-hover:text-brand-700">
                {o.name}
                {o.verified && <span className="ms-1 text-emerald-700" title={t("Verified organization")}>✓</span>}
              </h2>
              <p className="muted">{[o.sector, [o.city, o.country].filter(Boolean).join(", ")].filter(Boolean).join(" · ") || "—"}</p>
              <p className="mt-3 text-sm font-medium text-brand-700">{t("{n} open job(s)", { n: o.open_jobs })} →</p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
