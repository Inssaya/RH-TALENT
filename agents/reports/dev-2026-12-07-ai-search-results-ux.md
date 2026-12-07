# Senior Engineer report — 2026-12-07 — AI search results UX fix

## Task
Boss diagnosed (live API testing, not a guess): backend AI search (`GET /public/jobs?mode=ai&q=...`)
genuinely does semantic re-ranking via pgvector cosine distance — confirmed responsive to query meaning.
The actual bug was entirely in `frontend/app/jobs/page.tsx`: it had zero awareness of `mode=ai`, so an AI
search landing on `/jobs` looked indistinguishable from a plain keyword search (same "Jobs" h1, same
"{n} job(s)" line, same Keywords/City/Work-mode/Contract form with no hidden `mode` field — any resubmit
silently dropped back to ILIKE search), plus the backend always returned `total: 30` (every seeded job,
reordered) which read as "showing everything" rather than "these are your best matches."

## Changes made

### Backend — `backend/app/routers/public.py::search()`
The `mode == "ai"` branch no longer paginates the full job set. Like `matching.recommend_jobs` (the
existing proven pattern), it now returns only the top `AI_MATCH_LIMIT = 20` nearest jobs by cosine distance
and reports `total` as the actual number returned, not the full published-jobs count:
```python
if mode == "ai" and q.strip():
    AI_MATCH_LIMIT = 20
    query_emb = embed(q.strip()[:4000])
    rows = db.execute(stmt.order_by(JobVersion.embedding.cosine_distance(query_emb))
                      .limit(AI_MATCH_LIMIT)).all()
    return {"total": len(rows), "page": 1, "items": [public_job(j, o) for j, o in rows]}
```
Judgment call: capped by count (top 20), not a cosine-distance threshold — no existing threshold constant
for job-search relevance to reuse (`shortlist.py`'s `threshold: float = 65.0` is for the *scoring* pipeline,
a different metric space, not cosine distance), and `recommend_jobs` itself caps by count (`limit=20`) with
no hard similarity cutoff either, so this stays consistent with the one existing precedent in the codebase.
Page/offset params are now ignored in AI mode (always the same top-20); existing ILIKE/Filters branch is
completely untouched.

### Frontend — `frontend/app/jobs/page.tsx`
Added `isAi = sp.mode === "ai" && !!sp.q?.trim()` — deliberately mirrors the backend's own condition for
taking the AI path, so the UI never claims "AI mode" when the backend actually fell back to a plain listing
(e.g. `mode=ai` with no `q`).

When `isAi`:
- Header becomes a small "AI search" label + `AI matches for: "<query>"` h1, replacing the generic "Jobs"
  h1.
- The Keywords/City/Work-mode/Contract grid form is replaced with a single query box (matching the
  homepage `SearchBox`'s AI-mode field) with a `<input type="hidden" name="mode" value="ai">`, so
  resubmitting from this page stays in AI mode instead of silently reverting to keyword search.
- The count line becomes "{n} AI-matched job(s) for your search" plus an explicit "Use Filters search
  instead" link (drops `mode`, keeps `q`) — an intentional escape hatch rather than an accidental one.
- Pagination links are suppressed (AI mode is a fixed top-20, not paged).

When not `isAi` (default/Filters mode, no `mode=ai` or no `q`): page renders exactly as before — same form,
same "{n} job(s)" copy, same pagination. Verified unchanged behavior below.

No changes to `frontend/app/page.tsx` or `SearchBox.tsx` (out of scope per the Boss's note) or to the
homepage/`JobCard`.

## Verification (real stack, rebuilt via `docker compose up -d --build web api`, both reported `healthy`)

Backend, reproducing the Boss's exact test queries:
- `GET /public/jobs?mode=ai&q=nurse%20position%20in%20tunis` → `total: 20`, top result **Nurse**
  (Horizon Retail).
- `GET /public/jobs?mode=ai&q=warehouse%20logistics%20driver` → `total: 20`, top results **Logistics
  Coordinator** (Sahara Industries) and **Logistics Coordinator** (Maghreb Auto), then **Cariste
  magasinier** × 2 — same semantic ranking the Boss found, confirmed again after the `total` cap change.
- `GET /public/jobs?q=nurse` (no `mode`, i.e. plain keyword/Filters path) → `total: 1`, **Nurse** — ILIKE
  path untouched and still working.

Frontend, curling the rendered page HTML directly (SSR output, no client JS needed for this check):
- `/jobs?mode=ai&q=warehouse%20logistics%20driver` → `<h1>AI matches for: "warehouse logistics driver"</h1>`,
  hidden `mode=ai` input present in the form, "20 AI-matched job(s) for your search" + "Use Filters search
  instead" link present, job cards show Logistics Coordinator / Cariste magasinier at the top — matches the
  backend order.
- `/jobs?q=nurse` (Filters mode, no `mode` param) → `<h1>Jobs</h1>`, full Keywords/City labels present, "1
  job(s)", Nurse result — identical to the pre-change behavior.

Both confirm the fix: an AI search landing on `/jobs` is now visibly distinguishable from a manual filter
search, and plain Filters-mode searches are provably unaffected.

## Files touched
- `backend/app/routers/public.py`
- `frontend/app/jobs/page.tsx`

## Not touched (explicitly out of scope per the brief)
- `frontend/app/page.tsx`, `frontend/components/SearchBox.tsx` — homepage, already redesigned.
- `frontend/components/JobCard.tsx` — no changes needed.
