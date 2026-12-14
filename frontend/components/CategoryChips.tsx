"use client";
import { useRouter } from "next/navigation";
import { useApp } from "./Providers";

/**
 * Quick-start category chips below the search box. Each chip now filters on the real, structured
 * `Organization.sector` field (backfilled for all 10 seeded demo companies on 2026-12-13) via
 * `/jobs?sector=<value>`, instead of the old `mode=ai&q=...` AI-search workaround this component used
 * to document -- that workaround predated the sector backfill and was never meant to be permanent; it
 * also interacted badly with the AI-search relevance threshold added the same day (a single generic
 * word like "tech" doesn't carry enough signal for a hash-embedding semantic match, so "Tech" started
 * returning 0 results despite 9+ real tech jobs existing).
 *
 * Labels are intentionally real organization sectors (confirmed via `backend/app/cli.py`'s
 * `backfill_sectors`/`seed_demo`: "tech", "finance", "healthcare", "logistics", "retail", "automotive",
 * "consulting", "manufacturing" -- all lowercase, one seeded org each except "tech" which has three),
 * not the previous HR/Marketing/Sales set: `sector` describes an organization's *industry*, not a job's
 * *function/department*, and no seeded (or recruiter-editable) org has "hr"/"marketing"/"sales" as its
 * sector -- those would be a different, not-yet-modeled field and would always structurally return zero
 * results here, the same empty-chip problem this change is fixing. Picked 5 of the 8 real sectors for
 * broad recognizability.
 */
const CATEGORIES: { label: string; sector: string }[] = [
  { label: "Tech", sector: "tech" },
  { label: "Finance", sector: "finance" },
  { label: "Healthcare", sector: "healthcare" },
  { label: "Retail", sector: "retail" },
  { label: "Logistics", sector: "logistics" },
];

export default function CategoryChips() {
  const { t } = useApp();
  const router = useRouter();
  return (
    <div className="flex flex-wrap justify-center gap-2">
      {CATEGORIES.map(({ label, sector }) => (
        <button key={label} type="button"
                onClick={() => router.push(`/jobs?${new URLSearchParams({ sector })}`)}
                className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition hover:border-slate-400 hover:text-slate-900">
          {t(label)}
        </button>
      ))}
    </div>
  );
}
