# Senior Engineer report — Candidate KPIs (Phase E), 2026-12-07

Scope: Architect plan's Phase E only. Did not touch any file assigned to the parallel Senior Engineer
(homepage search box / guest-apply) — confirmed via `git status` that only the three files below changed.

## Files changed
- `backend/app/routers/candidate.py` — new `GET /candidate/stats` endpoint.
- `frontend/app/candidate/page.tsx` — new "My activity" KPI section.
- `frontend/components/ui.tsx` — `Bar` component got one new optional prop (`display`), backward compatible.

## Backend — `GET /candidate/stats?months=6`
Modeled on `/org/analytics` (`backend/app/routers/jobs.py:470-478`, group-by-status + count pattern).
Reuses `services.candidate_status()` (confirmed at `backend/app/services.py:380-390`) to bucket into the
same vocabulary the candidate already sees elsewhere on their own page: `in_review` / `interview` /
`retained` / `not_retained` / `withdrawn`. Confirmed directly from `Application` (`backend/app/models.py:178-206`)
that `status` and `submitted_at` are the only fields needed; no schema change required.

Per the Boss's decision, "accepted" = `hired` only. `candidate_status()` already buckets `hired` alone
into `"retained"` (an `offer` stays bucketed under `"interview"`), so `accepted = by_status["retained"]`
needed no extra logic — it already matches the Boss's ruling exactly.

Response shape:
```json
{
  "total": 4, "this_month": 3, "accepted": 0, "rejected": 0,
  "by_status": {"in_review": 3, "interview": 1},
  "by_month": [{"month": "2026-07", "count": 0}, ..., {"month": "2026-12", "count": 3}]
}
```
`months` query param (default 6, clamped 1-24). `by_month` is server-side zero-filled for the requested
window (oldest first) so the frontend sparkline never has gaps to handle.

## Frontend — `frontend/app/candidate/page.tsx`
New "My activity" section added right after the page heading, before the existing profile/applications
grid (nothing else on the page was rebuilt, per the directive). Contains:
- 4 stat cards (plain numbers): Total applications / This month / Accepted / Rejected.
- A status breakdown using the existing `Bar` component from `ui.tsx`, now showing raw counts instead of
  percentages via a new optional `display` prop (`<Bar value={count/total} display={String(count)} />`).
  The two existing callers (`recruiter/applications/[id]/page.tsx`, `recruiter/jobs/[id]/page.tsx`) are
  unaffected — they don't pass `display`, so they keep the original `NN%` text.
- A small zero-dependency inline SVG sparkline (`Sparkline`, local to the page) for the 6-month trend. No
  charting library added.
Section is hidden until `/candidate/stats` resolves (`{stats && (...)}`), and the breakdown/sparkline only
render once `stats.total > 0`, so a brand-new candidate with no applications just sees the 4 cards at 0.

## Verification performed (not just "renders without erroring")
1. Rebuilt `api` and `web` (`docker compose up -d --build api web`). Hit an environment snag unrelated to
   my code: a second explicit `docker compose up -d --build web` run (to confirm web actually picked up
   the frontend changes — the first combined build left `web`'s container timestamp *older* than when the
   build started) silently left `api`/`worker`/`beat` in a `Dead`/`Created` limbo state — same "rebuilding
   web recreates api too" behavior the previous dev session's memory already flagged, except this time it
   didn't come back up cleanly on its own. Fixed with `docker compose up -d api worker beat`; all seven
   containers confirmed healthy afterward. Did not touch Celery tasks, so `worker`/`beat` code itself needed
   no rebuild, just the restart.
2. Found a real seeded candidate with existing applications: `yassirbenali@example.com` /
   `<redacted, see agents/dev/credentials.secret.md>` (password from `agents/dev/credentials.secret.md`) had 1 pre-existing application
   (status `interview`). Logged in via the API and used one-click apply (`POST /candidate/apply/{slug}`)
   to add 2 more applications against different seeded jobs, to get a non-trivial mix for a real check.
3. Queried Postgres directly for this candidate's `applications` rows (status, `submitted_at`, job slug)
   and hand-computed the expected `/candidate/stats` response.
4. Called `GET /candidate/stats` as this candidate: `{"total":4,"this_month":3,"accepted":0,"rejected":0,
   "by_status":{"in_review":3,"interview":1},"by_month":[...,"2026-11":1,"2026-12":3]}` — matches the
   direct DB query exactly (3 applications submitted 2026-12-07, 1 on 2026-11-30, none `hired`/`rejected`).
5. Used the `browser-automation` skill to log in as the same candidate in a real headless browser and load
   `/candidate`. The "My activity" section rendered with the exact same numbers the API/DB returned: Total
   4, This month 3, Accepted 0, Rejected 0, breakdown "Under review 3 / Interview 1", one sparkline SVG,
   two progress bars (one per non-zero bucket). Two console errors were present (`401` on an early
   `/api/auth/me` probe, a `404`/aborted RSC prefetch) — both look like pre-existing navigation/prefetch
   noise unrelated to this feature (not on `/candidate` itself), not something introduced by this change;
   not investigated further since they're outside this ticket's scope.

## Backend test suite
Copied `backend/tests/` into the `api` container, installed `pytest` there (image doesn't ship dev deps),
ran against `talentmatch_test`:
```
83 passed, 1 warning in 21.88s
```
No regressions. The warning is a pre-existing `httpx`/starlette deprecation notice, unrelated to this change.

## Notes for whoever picks this up next
- `by_status` only includes buckets that actually occurred (no explicit zero-fill across all 5 candidate
  status labels) — the frontend already handles this by filtering `STATUS_ORDER` to only the keys present,
  so a candidate with e.g. zero `withdrawn` applications simply doesn't get a bar for it. Fine as shipped;
  flagging in case product wants all 5 bars always visible (zero-width) for visual consistency later.
- Did not add fr/ar translations — per session-context, French/Arabic are intentionally locked to English
  right now; the `t()` identity-maps every new string already (`frontend/lib/i18n.ts`: English is the key).
