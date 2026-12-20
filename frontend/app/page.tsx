import Link from "next/link";
import JobCard, { PublicJob } from "@/components/JobCard";
import SearchBox from "@/components/SearchBox";
import CategoryChips from "@/components/CategoryChips";
import { serverApi } from "@/lib/api";
import { getT } from "@/lib/locale";

export default async function Home() {
  const { t } = await getT();
  const data = await serverApi<{ total: number; items: PublicJob[] }>("/public/jobs", 30);

  return (
    <div className="space-y-12">
      <section className="rounded-3xl border border-slate-200 bg-gradient-to-b from-white to-brand-50/40 px-6 py-14 text-center shadow-[0_1px_2px_rgba(16,24,40,0.04)] sm:px-10 sm:py-20">
        <h1 className="mx-auto max-w-2xl text-4xl font-extrabold tracking-tight text-ink sm:text-5xl">
          {t("Our AI finds your best-fit jobs.")}
        </h1>
        <p className="mx-auto mt-3 max-w-xl text-base text-slate-500">
          {t("Describe what you want, upload your CV, or filter — a human always makes the final call.")}
        </p>
        <div className="mt-8 flex justify-center">
          <SearchBox />
        </div>
        <div className="mt-6">
          <CategoryChips />
        </div>
      </section>
      <section className="mt-6 grid gap-4 sm:grid-cols-3">
        {[
          ["Know why you're ranked", "Every application gets a plain-language explanation, not a black box."],
          ["A human decides, always", "The AI never rejects you automatically. A recruiter makes every call."],
          ["Track it, no ghosting", "Follow your application status anytime with your personal tracking link."],
        ].map(([title, body]) => (
          <Link key={title} href="/how-ai-works" className="card transition hover:-translate-y-px hover:border-slate-300 hover:shadow-md">
            <h3 className="font-semibold">{t(title)}</h3>
            <p className="muted mt-1">{t(body)}</p>
          </Link>
        ))}
      </section>

      <section>
        <div className="mb-4 flex items-end justify-between">
          <h2 className="h1">{t("Latest jobs")}</h2>
          <span className="flex items-center gap-4 text-sm font-medium">
            <Link href="/external-jobs" className="text-slate-500 underline hover:no-underline">{t("External jobs")}</Link>
            <Link href="/jobs" className="text-slate-900 underline hover:no-underline">{t("See all jobs")} →</Link>
          </span>
        </div>
        {data && data.items.length > 0 ? (
          <div className="grid gap-3 sm:grid-cols-2">{data.items.slice(0, 8).map((j) => <JobCard key={j.slug} job={j} t={t} />)}</div>
        ) : (
          <p className="muted">{t("No job is published yet.")}</p>
        )}
      </section>
    </div>
  );
}
