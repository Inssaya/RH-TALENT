# Senior Engineer report: external jobs feature, steps 3-6 complete

By: Senior Engineer. Date: 2026-12-14.
Plan followed: `agents/reports/architect-plan-2026-12-13-external-jobs.md`.
Starting point: `ExternalJob` model + migration (applied) and `search_postings()`/`extract_job()`
already in place.

## What was built

**`backend/app/ai/external_jobs.py`** - added `save_external_job(db, extracted) -> ExternalJob | None`.
Defensive by design (input is LLM output over untrusted web text): returns `None` on no/unusable
input (missing url, or no title and no company_name). Dedup key is `sha256(url.strip().lower())`;
an existing row just gets `fetched_at` refreshed (no duplicate insert). New rows get a slug via
`services.unique_slug`, `source_name` from `urllib.parse.urlparse(url).netloc`, and a best-effort
embedding (`embed()` wrapped in try/except, falls back to `None` on failure). `db.add` + `db.flush`,
no commit (caller/`_run()` commits).

**`backend/app/cli.py`** - `pull-external-jobs --query <str> --max-results <int=5>` (argparse
subparser, same pattern as the other `tm` commands). Opens a session, runs
`search_postings -> extract_job -> save_external_job` for each result, commits once, prints
`"saved N new, M duplicates, K skipped"`. To tell "new" from "duplicate" without changing
`save_external_job`'s fixed return type, the CLI checks for an existing `dedup_key` row itself
*before* calling `save_external_job`.

**`backend/app/routers/public.py`** - added `public_external_job(ext)` (same dict shape as
`public_job()`, plus `external_url`/`source_name`, no `slug`). In `search()`'s plain-keyword path
(not the `mode=ai` path, which returns earlier and is untouched), when `q` is set: query
`ExternalJob` (`status="active"`, ILIKE on title/company_name/description), convert, concat with
the internal results, sort by `published_at` descending, slice to the existing page size of 20.
`total` still reflects internal jobs only (per the plan: "doesn't need to be exact at scale").

**`frontend/components/JobCard.tsx`** - `PublicJob.slug` made optional; added
`external_url?`/`source_name?`. One branch: when `external_url` is set, the card is an `<a
target="_blank" rel="noopener noreferrer">` straight to the real posting, and the company line
shows `via {source_name}` instead of the verified checkmark. No detail page, no `ApplyPanel`
change, no i18n added (`t("via")` resolves to `"via"` unchanged since the active locale is
permanently `en` — matches the existing "English returns the key unchanged" convention in
`lib/i18n.ts`).

**`backend/app/tasks.py`** - added `EXTERNAL_JOB_QUERIES` (13 queries: the `evaluation.OCCUPATIONS`
English role names, each paired with a seed-data Moroccan city), `_pull_external_jobs(db)` (runs
the full query list, each query in its own try/except so one bad query doesn't abort the batch,
returns a `{queries, saved_or_refreshed, failed_queries}` summary), the `pull_external_jobs` Celery
task (`_run()`-wrapped, same as `retention`/`alerts`), a `"pull-external-jobs"` beat entry
(`crontab(hour=4, minute=0)`, daily off-peak like `retention-purge`'s `hour=3`), and a `"low"`
queue route alongside the other non-latency-critical tasks.

## Verification

Rebuilt `api`, `worker`, `beat` (and `web`, see deviation below) via
`docker compose up -d --build api worker beat` / `... web` — all came up healthy.

**Dedup test** (step 4), same query run twice via
`docker compose exec api python -m app.cli pull-external-jobs --query "backend developer Casablanca" --max-results 5`:

```
# run 1
saved 5 new, 0 duplicates, 0 skipped
# run 2 (same query)
saved 0 new, 5 duplicates, 0 skipped
```

Rows inspected directly in Postgres are real postings, not hallucinated (titles/companies/URLs
checked against distinct real domains: `casablanca.ma.expertini.com`, `ma.trabajo.org`,
`www.crawljobs.com`, `www.bayt.com`; companies include Yakeey, Mindera, Digital Virgo, Inetum
Offshore Maroc, Ssc Hr Solutions). `fetched_at` on the second run is later than the first,
confirming the re-affirm path, not a blind re-insert.

**Frontend integration**, checked end-to-end with a headless browser against the rebuilt stack:
`http://localhost/jobs?q=backend+developer` renders two job cards reading "... via
casablanca.ma.expertini.com" / "... via www.bayt.com" (no verified checkmark), and their actual
`<a>` tags resolve to `target="_blank"`, `rel="noopener noreferrer"`, `href` equal to the real
external URL (e.g. `https://www.bayt.com/en/morocco/jobs/java-backend-developer-jobs-in-casablanca`)
— no `/jobs/[slug]` link for these. 0 console errors, 0 failed requests on that page load. Backend
`GET /api/public/jobs?q=backend+developer` returns the same two rows in `items` with
`external_url`/`source_name` set and no internal matches (`total: 0`), confirming the concat+sort+
slice merge in `public.py`.

Homepage (`frontend/app/page.tsx`) was not modified — it already renders through the same
`JobCard`, so it picks up external jobs for free, as the plan expected.

## Deviations from the plan, and why

1. **Rebuilt `web` in addition to `api`/`worker`/`beat`.** The task's Docker-gotcha note named only
   the backend services, but `frontend/Dockerfile` also uses `COPY` (no bind mount) — leaving `web`
   un-rebuilt would have meant `JobCard.tsx`'s changes never actually went live, silently failing
   the "durable, not wiped by a later recreate" goal the note itself set. Low-risk, so I rebuilt it
   rather than leave the frontend half of the feature undeployed.
2. **`save_external_job`'s new-vs-duplicate distinction lives in the caller, not the function.**
   The spec fixed `save_external_job`'s return type to `ExternalJob | None` (no way to also signal
   "was this new"), so both `cli.py`'s `pull_external_jobs` and `tasks.py`'s `_pull_external_jobs`
   check for an existing `dedup_key` row themselves before calling it, rather than changing the
   function's contract.
3. **Beat query list**: used the exact English occupation names from `evaluation.OCCUPATIONS`
   (Data Scientist, Data Engineer, Back-end/Front-end Developer, Accountant, Financial Analyst,
   Maintenance/Quality Technician, Logistics Coordinator, B2B Sales Representative, Digital
   Marketing Specialist, Recruitment Officer, Nurse) paired with seed-data cities
   (Casablanca/Rabat/Tanger/Morocco), per the Boss's note to check `OCCUPATIONS` as the taxonomy
   instead of inventing a new list.

## Not touched (per constraints)

No i18n added (French/Arabic stay locked out); no company logos; no `/jobs/[external-slug]`
detail page; no `ApplyPanel` changes; no Alembic migration (table already existed); Phase 2
(direct company career-page scraping) untouched.

## Files changed

- `backend/app/ai/external_jobs.py` (added `save_external_job`)
- `backend/app/cli.py` (added `pull_external_jobs` command + subparser)
- `backend/app/routers/public.py` (added `public_external_job`, merged into `search()`)
- `backend/app/tasks.py` (added `EXTERNAL_JOB_QUERIES`, `_pull_external_jobs`, `pull_external_jobs`
  task, beat entry, queue route)
- `frontend/components/JobCard.tsx` (external-job branch: badge + external link)
