import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import JobCard, { PublicJob } from "@/components/JobCard";
import { serverApi } from "@/lib/api";
import { getT } from "@/lib/locale";

type Org = {
  name: string; slug: string; sector: string; size: string; city: string; country: string; website: string;
  description: string; verified: boolean; jobs: PublicJob[];
};

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const org = await serverApi<Org>(`/public/organizations/${slug}`, 60);
  return { title: org ? org.name : "Company" };
}

export default async function Company({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const { t } = await getT();
  const org = await serverApi<Org>(`/public/organizations/${slug}`, 30);
  if (!org) notFound();
  const facts = [org.sector, [org.city, org.country].filter(Boolean).join(", "), org.size].filter(Boolean);
  return (
    <div className="space-y-6">
      <Link className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-ink" href="/companies">← {t("All companies")}</Link>
      <section className="card space-y-2">
        <h1 className="h1">
          {org.name}
          {org.verified && <span className="ms-2 text-base text-emerald-700" title={t("Verified organization")}>✓</span>}
        </h1>
        {facts.length > 0 && <p className="muted">{facts.join(" · ")}</p>}
        {org.description && <p className="whitespace-pre-line text-sm text-slate-700">{org.description}</p>}
        {org.website && (
          <p className="text-sm"><a className="text-brand-700 underline" href={org.website} target="_blank" rel="noopener noreferrer">{t("Company website")}</a></p>
        )}
      </section>
      <section className="space-y-3">
        <h2 className="h2">{t("Open jobs")} ({org.jobs.length})</h2>
        {org.jobs.length === 0 ? <div className="card text-sm text-slate-500">{t("This company has no open job right now.")}</div>
          : <div className="grid gap-3 sm:grid-cols-2">{org.jobs.map((j) => <JobCard key={j.slug} job={j} t={t} />)}</div>}
      </section>
    </div>
  );
}
