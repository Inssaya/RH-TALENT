"use client";
import { useRouter } from "next/navigation";
import { useApp } from "./Providers";

/**
 * Quick-start category chips below the search box. `Organization.sector` doesn't exist as a populated
 * field yet (every seeded demo company has it empty — a known backend gap, out of scope for this visual
 * task), so these can't filter on a real structured field today. Instead each chip submits a plain-text
 * query through the same "AI search" mode the main search box uses (mode=ai&q=...), which the existing
 * pgvector semantic search on /public/jobs already handles — so clicking a chip returns real, sensible
 * results instead of being a dead end. Kept short (5) and plain (no icons) per the minimal-homepage brief.
 */
const CATEGORIES: { label: string; query: string }[] = [
  { label: "Tech", query: "tech jobs" },
  { label: "Finance", query: "finance jobs" },
  { label: "HR", query: "HR jobs" },
  { label: "Marketing", query: "marketing jobs" },
  { label: "Sales", query: "sales jobs" },
];

export default function CategoryChips() {
  const { t } = useApp();
  const router = useRouter();
  return (
    <div className="flex flex-wrap justify-center gap-2">
      {CATEGORIES.map(({ label, query }) => (
        <button key={label} type="button"
                onClick={() => router.push(`/jobs?${new URLSearchParams({ mode: "ai", q: query })}`)}
                className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition hover:border-slate-400 hover:text-slate-900">
          {t(label)}
        </button>
      ))}
    </div>
  );
}
