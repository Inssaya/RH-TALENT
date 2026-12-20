"use client";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { useApp } from "./Providers";
import { Alert, Spinner } from "./ui";
import { IconArrowRight, IconSearch, IconSliders, IconUpload } from "./icons";
import { api } from "@/lib/api";
import JobCard, { PublicJob } from "./JobCard";

type Mode = "ai" | "cv" | "filters";
type AiStatus = "idle" | "loading" | "done" | "error";

const HINTS: Record<Mode, string> = {
  ai: "Describe what you're looking for in your own words — e.g. \"data engineering job in Casablanca\".",
  cv: "Upload your CV. We'll read it and match you to the jobs that fit best — no account needed.",
  filters: "Search by job title, skill or company, and narrow down by city.",
};

const PLACEHOLDERS: Record<Mode, string> = {
  ai: "e.g. remote React job, or data engineering job in Casablanca…",
  cv: "",
  filters: "Job title, skill or company",
};

// scope "external" = the separate External jobs section (jobs found on other sites, linked out); same three
// modes, different endpoints and wording. Platform jobs and external jobs are never mixed in one result list.
export default function SearchBox({ scope = "jobs" }: { scope?: "jobs" | "external" }) {
  const { t } = useApp();
  const ext = scope === "external";
  const listPath = ext ? "/external-jobs" : "/jobs";
  const apiPath = ext ? "/public/external-jobs" : "/public/jobs";
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("ai");
  const [q, setQ] = useState("");
  const [city, setCity] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  // "AI search" answers inline, like a chat reply, instead of navigating to /jobs: a fetch straight
  // to the real pgvector-backed endpoint, a short response line, then the matching JobCards — all
  // right under the search box, on the homepage itself.
  const [aiStatus, setAiStatus] = useState<AiStatus>("idle");
  const [aiItems, setAiItems] = useState<PublicJob[]>([]);
  const [aiQuery, setAiQuery] = useState("");

  // "Search by CV" mode shares the same inline response pattern, backed by
  // POST /public/jobs/search-by-cv (stateless: the CV is parsed in memory, matched against jobs,
  // nothing is stored).
  const [cvStatus, setCvStatus] = useState<AiStatus>("idle");
  const [cvItems, setCvItems] = useState<PublicJob[]>([]);
  const [cvFileName, setCvFileName] = useState("");

  const MODES: { id: Mode; label: string; Icon: typeof IconSearch }[] = [
    { id: "ai", label: "AI search", Icon: IconSearch },
    { id: "cv", label: "Search by CV", Icon: IconUpload },
    { id: "filters", label: "Filters", Icon: IconSliders },
  ];

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setNote("");
    if (mode === "ai") {
      const query = q.trim();
      if (!query) { setNote(t("Type what you're looking for first.")); return; }
      setAiQuery(query);
      setAiStatus("loading");
      try {
        const qs = new URLSearchParams({ mode: "ai", q: query });
        const data = await api<{ total: number; items: PublicJob[] }>(`${apiPath}?${qs}`);
        setAiItems(data.items || []);
        setAiStatus("done");
      } catch {
        setAiStatus("error");
      }
    } else if (mode === "filters") {
      const qs = new URLSearchParams({ ...(q.trim() ? { q: q.trim() } : {}), ...(city.trim() ? { city: city.trim() } : {}) });
      router.push(`${listPath}?${qs}`);
    } else {
      if (!file) { setNote(t("Choose a CV file first.")); return; }
      setCvFileName(file.name);
      setCvStatus("loading");
      try {
        const fd = new FormData();
        fd.set("file", file);
        const data = await api<{ total: number; items: PublicJob[] }>(`${apiPath}/search-by-cv`, { method: "POST", body: fd });
        setCvItems(data.items || []);
        setCvStatus("done");
      } catch {
        setCvStatus("error");
      }
    }
  };

  return (
    <div className="w-full max-w-2xl rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center gap-1 border-b border-slate-100 px-2 pt-2" role="tablist" aria-label={t("Search mode")}>
        {MODES.map(({ id, label, Icon }) => (
          <button key={id} type="button" role="tab" aria-selected={mode === id}
                  onClick={() => { setMode(id); setNote(""); setAiStatus("idle"); setCvStatus("idle"); }}
                  className={`flex items-center gap-1.5 rounded-t-lg px-3 py-2 text-sm font-medium transition ${
                    mode === id
                      ? "border-b-2 border-slate-900 text-slate-900"
                      : "border-b-2 border-transparent text-slate-500 hover:text-slate-900"
                  }`}>
            <Icon className="h-4 w-4" />
            {t(label)}
          </button>
        ))}
      </div>
      <form onSubmit={submit} className="space-y-2 p-3 sm:p-4">
        <p className="text-xs text-slate-500">{t(HINTS[mode])}{ext && mode !== "filters" ? " " + t("Results are jobs from other websites.") : ""}</p>
        {mode === "cv" ? (
          <div className="flex items-center gap-2">
            <input ref={fileRef} type="file" className="input flex-1" accept=".pdf,.docx,.odt,.rtf,.txt,.png,.jpg,.jpeg,application/pdf,image/*"
                   onChange={(e) => setFile(e.target.files?.[0] || null)} />
            <button type="submit"
                    className="flex h-10 shrink-0 items-center gap-2 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white transition hover:bg-slate-800">
              {t("Search")}
              <IconArrowRight className="h-4 w-4" />
            </button>
          </div>
        ) : mode === "filters" ? (
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <input value={q} onChange={(e) => setQ(e.target.value)} className="input flex-1" placeholder={t(PLACEHOLDERS.filters)} />
            <input value={city} onChange={(e) => setCity(e.target.value)} className="input sm:max-w-44" placeholder={t("City")} />
            <button type="submit"
                    className="flex h-10 shrink-0 items-center gap-2 self-end rounded-lg bg-slate-900 px-4 text-sm font-medium text-white transition hover:bg-slate-800 sm:self-auto">
              {t("Search")}
              <IconArrowRight className="h-4 w-4" />
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <input value={q} onChange={(e) => setQ(e.target.value)} className="input flex-1" placeholder={t(PLACEHOLDERS.ai)} />
            <button type="submit"
                    className="flex h-10 shrink-0 items-center gap-2 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white transition hover:bg-slate-800">
              {t("Search")}
              <IconArrowRight className="h-4 w-4" />
            </button>
          </div>
        )}
        {note && <Alert kind="warning">{note}</Alert>}
      </form>
      {mode === "ai" && aiStatus !== "idle" && (
        <div className="border-t border-slate-100 p-3 sm:p-4">
          {aiStatus === "loading" && <Spinner />}
          {aiStatus === "error" && (
            <Alert kind="error">{t("Something went wrong while searching. Please try again.")}</Alert>
          )}
          {aiStatus === "done" && (
            <>
              <p className="text-sm text-slate-700" role="status">
                {aiItems.length > 0
                  ? t(`I found {count} job${aiItems.length === 1 ? "" : "s"} matching "{query}".`, { count: aiItems.length, query: aiQuery })
                  : t('I couldn\'t find anything for "{query}". Try different words.', { query: aiQuery })}
              </p>
              {aiItems.length > 0 && (
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  {aiItems.map((j) => <JobCard key={j.slug} job={j} t={t} />)}
                </div>
              )}
            </>
          )}
        </div>
      )}
      {mode === "cv" && cvStatus !== "idle" && (
        <div className="border-t border-slate-100 p-3 sm:p-4">
          {cvStatus === "loading" && <Spinner />}
          {cvStatus === "error" && (
            <Alert kind="error">{t("Something went wrong while reading your CV. Please try again.")}</Alert>
          )}
          {cvStatus === "done" && (
            <>
              <p className="text-sm text-slate-700" role="status">
                {cvItems.length > 0
                  ? t(`I found {count} job${cvItems.length === 1 ? "" : "s"} matching your CV ({name}).`, { count: cvItems.length, name: cvFileName })
                  : t("I couldn't find a good match for your CV. Try AI search or Filters instead.")}
              </p>
              {cvItems.length > 0 && (
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  {cvItems.map((j) => <JobCard key={j.slug} job={j} t={t} />)}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
