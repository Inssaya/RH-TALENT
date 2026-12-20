"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/components/Providers";
import { ScoreBadge, Spinner, STATUS_LABEL, StatusChip, useGuard } from "@/components/ui";
import { Job } from "@/lib/types";

type Row = {
  id: string; name: string; title: string; job_id: string; job_title: string; status: string; score: number | null;
  submitted_at: string; interview: string; knockout_failed: boolean; human_review_requested: boolean; processing: string;
};
type Page = { total: number; page: number; items: Row[] };

const STATUSES = ["new", "shortlisted", "to_contact", "interview", "offer", "hired", "rejected", "withdrawn"];
const INTERVIEWS: [string, string][] = [["none", "No AI interview"], ["invited", "Invited"], ["started", "In progress"],
  ["completed", "Answered"], ["evaluated", "Evaluated"], ["expired", "Expired"]];

// One place to see every application of the organization across its jobs. The per-job shortlist remains the
// working view for deciding; this page is for finding someone fast and seeing what needs attention.
export default function Applications() {
  const { t, locale } = useApp();
  const user = useGuard("recruiter");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [f, setF] = useState({ q: "", status: "", job_id: "", interview: "", sort: "recent" });
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page | null>(null);

  useEffect(() => { if (user) api<Job[]>("/jobs").then(setJobs); }, [user]);
  useEffect(() => {
    if (!user) return;
    const qs = new URLSearchParams({ ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)), page: String(page) });
    api<Page>(`/applications?${qs}`).then(setData);
  }, [user, f, page]);
  if (!user) return <Spinner />;
  const set = (k: string, v: string) => { setPage(1); setF({ ...f, [k]: v }); };

  return (
    <div className="space-y-6">
      <div><h1 className="h1">{t("Applications")}</h1><p className="muted">{t("Every application to your jobs, in one place.")}</p></div>
      <form className="card grid gap-3 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr_1fr]" role="search" onSubmit={(e) => e.preventDefault()}>
        <div><label className="label" htmlFor="q">{t("Search")}</label>
          <input id="q" className="input" value={f.q} onChange={(e) => set("q", e.target.value)} placeholder={t("Name, headline or job")} /></div>
        <div><label className="label" htmlFor="job">{t("Job")}</label>
          <select id="job" className="input" value={f.job_id} onChange={(e) => set("job_id", e.target.value)}>
            <option value="">{t("All")}</option>{jobs.map((j) => <option key={j.id} value={j.id}>{j.title || t("Untitled")}</option>)}</select></div>
        <div><label className="label" htmlFor="status">{t("Status")}</label>
          <select id="status" className="input" value={f.status} onChange={(e) => set("status", e.target.value)}>
            <option value="">{t("All")}</option>{STATUSES.map((s) => <option key={s} value={s}>{t(STATUS_LABEL[s] || s)}</option>)}</select></div>
        <div><label className="label" htmlFor="iv">{t("AI interview")}</label>
          <select id="iv" className="input" value={f.interview} onChange={(e) => set("interview", e.target.value)}>
            <option value="">{t("All")}</option>{INTERVIEWS.map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}</select></div>
        <div><label className="label" htmlFor="sort">{t("Sort by")}</label>
          <select id="sort" className="input" value={f.sort} onChange={(e) => set("sort", e.target.value)}>
            <option value="recent">{t("Most recent")}</option><option value="score">{t("Highest score")}</option></select></div>
      </form>
      {!data ? <Spinner /> : (
        <>
          <p className="muted">{t("{n} application(s)", { n: data.total })}</p>
          {data.items.length === 0 ? (
            <div className="card muted">{data.total === 0 && !Object.values(f).some((v, i) => v && i < 4)
              ? t("No application yet. They appear here as soon as candidates apply to your published jobs.")
              : t("No application matches these filters.")}</div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-slate-600"><tr>
                  <th className="px-4 py-2 text-start font-medium">{t("Candidate")}</th><th className="px-4 py-2 text-start font-medium">{t("Job")}</th>
                  <th className="px-4 py-2 text-start font-medium">{t("Score")}</th><th className="px-4 py-2 text-start font-medium">{t("Status")}</th>
                  <th className="px-4 py-2 text-start font-medium">{t("AI interview")}</th><th className="px-4 py-2 text-start font-medium">{t("Applied")}</th></tr></thead>
                <tbody>{data.items.map((r) => (
                  <tr key={r.id} className="border-t border-slate-100">
                    <td className="px-4 py-3"><Link href={`/recruiter/applications/${r.id}`} className="font-medium text-brand-700 hover:underline">{r.name}</Link>
                      <div className="muted">{r.title || "—"}</div></td>
                    <td className="px-4 py-3"><Link href={`/recruiter/jobs/${r.job_id}`} className="hover:underline">{r.job_title}</Link></td>
                    <td className="px-4 py-3">{r.processing === "scored" ? <ScoreBadge score={r.score} /> : <span className="chip">{t("Processing")}</span>}
                      {r.knockout_failed && <div className="text-xs text-red-700">{t("Missing a must-have")}</div>}</td>
                    <td className="px-4 py-3"><StatusChip status={r.status} />{r.human_review_requested && <div className="text-xs text-amber-800">{t("Asked for a human review")}</div>}</td>
                    <td className="px-4 py-3 text-slate-600">{r.interview ? t(INTERVIEWS.find(([k]) => k === r.interview)?.[1] || r.interview) : "—"}</td>
                    <td className="px-4 py-3 text-slate-500">{new Date(r.submitted_at).toLocaleDateString(locale)}</td>
                  </tr>))}</tbody>
              </table>
            </div>
          )}
          <div className="flex justify-between">
            {page > 1 ? <button className="btn-secondary" onClick={() => setPage(page - 1)}>← {t("Previous")}</button> : <span />}
            {data.total > page * 25 ? <button className="btn-secondary" onClick={() => setPage(page + 1)}>{t("Next")} →</button> : <span />}
          </div>
        </>
      )}
    </div>
  );
}
