# Senior Engineer report — 2026-12-07 — Homepage "AI search" made inline/chat-like

## Task
The Boss wanted the homepage's "AI search" mode to stop navigating to `/jobs` and instead behave like a
chat reply: submit the query → a short response line ("I found N jobs matching …") → the matching job
cards, all directly under the search box, on `/` itself. "Search by CV" to get the same treatment if
reasonably in scope; otherwise flag it as a separate, larger piece of work.

## What changed
`frontend/components/SearchBox.tsx` only (no backend change needed — Task 5/8's `GET /public/jobs?mode=ai&q=`
endpoint, capped at 20 results by cosine distance, was already proven working):

- Removed the `router.push("/jobs?mode=ai&...")` call for the "AI search" tab's submit handler entirely.
- `submit()` for `mode === "ai"` is now `async`: validates the query is non-empty (shows the existing amber
  "Type what you're looking for first." note otherwise, no request sent), then calls
  `api<{total; items: PublicJob[]}>(`/public/jobs?${qs}`)` from `lib/api.ts` (the same browser-side
  fetch-wrapper helper used everywhere else client-side — GET with query params needs no special handling,
  it's just a path string).
- New local state: `aiStatus` (`idle|loading|done|error`), `aiItems: PublicJob[]`, `aiQuery: string`.
- New render block directly below the `<form>`, inside the same bordered search-box card, shown only in
  `mode === "ai"` once a search has been attempted:
  - `loading` → the existing shared `Spinner` from `ui.tsx`.
  - `error` (network/API failure) → the existing shared `Alert kind="error"`.
  - `done` → a `role="status"` response line ("I found {n} job(s) matching "{query}"." or "I couldn't find
    anything for "{query}". Try different words." for zero results), then — if any — the same `JobCard`
    component `/jobs` and the homepage's "Latest jobs" section already use, in the same `grid sm:grid-cols-2`
    layout, so there's no new card styling to maintain.
- Switching tabs resets `aiStatus` back to `idle` so an old inline result doesn't linger if the user flips
  to Filters/CV and back.
- "Filters" mode is untouched — still `router.push("/jobs?...")`, the full browse/paginate experience, as
  directed.
- "Search by CV": left as the existing inline placeholder note ("Search by CV is coming soon…" — unchanged
  behavior, no fetch attempted). See scope note below.

No backend file touched. No other frontend file touched.

## Search-by-CV — explicitly scoped out, as flagged last round too
Confirmed again (this was already noted in Task 7's report, still true): there is no real anonymous
CV-matching endpoint. `POST /public/jobs/{slug}/extract-cv` is a single-job guest-apply helper (parses a CV
in memory, returns name/email/phone for a confirmation step) — not a "take a CV, return a ranked job list"
search. Building that is a real backend feature (embed the CV's extracted profile text, same
`cosine_distance` pattern as `matching.recommend_jobs`/the AI-search endpoint, expose it as a new public
route) — a separate, non-trivial unit of work, not a frontend wiring task. I did not build it this round.
The inline rendering pattern in `SearchBox.tsx` (status state machine + response line + `JobCard` grid) is
written generically enough to reuse as-is for "cv" mode the day that endpoint exists — it would just need
its own `aiStatus`-shaped state (or the same one renamed) wired to a file-upload fetch instead of a text
query.

## Verification (docker compose up -d --build web, then browser-automation skill)
Rebuild succeeded, `web` came up healthy. `api` also recreated/restarted on its own as part of the same
`up -d --build web` (same unexplained behavior noted in Task 3/5's memory — not investigated again, not
blocking).

Real headless-browser checks against `http://localhost/`:
1. **Real query** ("data engineering job in Casablanca"): URL stayed `http://localhost/` after submit (no
   navigation). Response line rendered: *"I found 20 jobs matching "data engineering job in
   Casablanca"."* 20 `JobCard`s rendered directly below it, genuinely relevant top results (`Ingénieur
   Data` / `Data Scientist` roles ranked first) — confirms the real pgvector semantic search is driving
   this, not a stub.
2. **Nonsense query** ("zzqxw nonsense gibberish quantum unicorn"): URL stayed `/`. Response line: *"I found
   20 jobs matching "zzqxw nonsense gibberish quantum unicorn"."* — still 20 cards. Worth flagging as a
   product/UX nuance, not a frontend bug: the backend (`mode=ai` branch, unchanged from Task 8) has no
   cosine-distance relevance threshold, only a count cap (`AI_MATCH_LIMIT=20`), so it always returns its 20
   nearest neighbors regardless of how irrelevant they are, and the "I couldn't find anything" copy I wrote
   is consequently unreachable in practice as long as ≥1 job is published. If the Boss wants a real "no good
   matches" experience for gibberish queries, that needs a distance-threshold decision on the backend
   (separate scope — flagging, not fixing speculatively).
3. **Search by CV tab**: switching tabs showed the expected upload hint; clicking Search with no file chosen
   showed the existing "Choose a CV file first." note; no crash, URL stayed `/`. Matches the documented
   placeholder behavior.
4. **Console/network**: no errors traceable to this change. Saw a `401` on `/api/auth/me` (expected —
   logged out, normal "no session" response, not a redirect since `/auth/*` paths are excluded from
   `api.ts`'s 401→login-redirect logic) and `net::ERR_ABORTED` entries for Next.js `_rsc` link-prefetch
   requests on the rendered job cards (normal router prefetching, not a bug). Two unrelated `404`s
   (consistent with earlier rounds' notes, not newly introduced).

One flaky-looking first pass is worth recording: an early scripted run showed 0 results for the real query
and only succeeded for the nonsense one run right after — turned out to be the `api` container mid-restart
(502s) from the same `docker compose up --build web` having bounced it, not a frontend bug. Re-ran once `api`
settled to `(healthy)` and both queries worked identically and repeatably after that.

## Files touched
- `frontend/components/SearchBox.tsx`
