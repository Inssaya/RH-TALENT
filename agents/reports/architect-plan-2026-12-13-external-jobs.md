# Plan: pull in related job offers from the web (search-API + LLM extraction)

By: the Architect. Date: 2026-12-13. Audience: the user, building this hands-on with the Boss teaching,
not an autonomous Dev agent.

Each numbered step is independently testable before moving to the next — don't jump ahead. The schema
decision is front-loaded since it needs sign-off before step 2 (Boss approved both open questions below,
see end of file).

## The schema decision — `ExternalJob` as its own table, NOT extending `Job`

`Job.organization_id` is a required FK, and Job rows are reachable from recruiter CRUD, admin, scoring,
matching, alerts, and anything joining `Application`/`Score`/`ShortlistSnapshot`. Making an externally-sourced
posting a `Job` row risks it silently entering a recruiter's dashboard, getting a shortlist policy, or
accepting a real `Application` with an unexplainable `Score` — a real audit problem for a product whose
pitch is "every score is explainable." Half of `Job`'s columns (shortlist policy, weights, blind_mode,
draft/version lifecycle) don't apply to an external listing anyway.

**Verdict: separate `ExternalJob` table.** Fields: `title`, `company_name` (plain text, no FK), `city`,
`country`, `remote`, `contract_type`, `description`, `skills` (JSONB list), `source_name` (e.g. "via
Tavily"), `source_url` (what "Apply" links to), `dedup_key` (unique), `embedding` (nullable `Vector`, same
pgvector/HNSW pattern as `JobVersion.embedding`), `posted_at`, `fetched_at`, `status`. Own `slug` too, same
`unique_slug` helper as `Job`.

**`JobCard.tsx` stays almost untouched**: backend emits external jobs in the same JSON shape `public_job()`
already returns, plus optional `external_url`/`source_name`. One branch in `JobCard`: if `external_url` is
set, link out instead of to `/jobs/[slug]`, badge instead of verified checkmark. No parallel component, no
detail page, no `ApplyPanel` awareness — the card's own link goes straight to the real external URL.

---

## Step 1 — get a search-API key and prove it works, before writing any app code

Why first: if the service doesn't return what's expected, better to find out with `curl` than three layers
into a Celery task.

1. Pick a provider (Tavily discussed — free-tier friendly, built for feeding LLMs clean snippets not raw
   HTML; any comparable API works the same way, user's call).
2. Run one raw query by hand before touching the repo:
   ```bash
   curl -s -X POST https://api.tavily.com/search \
     -H "Content-Type: application/json" \
     -d '{"api_key":"<your key>","query":"junior backend developer job Casablanca","max_results":5}'
   ```
3. Look at the real JSON shape — which field is the title snippet, which is the URL, which is the raw text.
   Map these from the real response in step 3, not from docs.
4. Don't add the key to `.env` yet — that's step 3.

**Done when**: a real JSON response with real job-posting URLs comes back.

---

## Step 2 — the data model: `ExternalJob` + its Alembic migration

Why a migration, not just editing `models.py`: the running Postgres container already has a schema;
Alembic evolves it without dropping data. `backend/alembic/versions/0004_password_changed_at.py` is the
cleanest style reference (plain `op.add_column`), though this is closer to `0001_initial_schema.py`'s
table-creation shape for just one table.

1. Add `ExternalJob` to `backend/app/models.py` near `Job`. Reuse the `pk()` helper for the UUID primary key.
2. Generate: `docker compose exec api alembic revision --autogenerate -m "external jobs"` (likely
   `0005_external_jobs.py`) — **read it, don't blindly trust it**. Check the HNSW index on `embedding` got
   generated correctly (`postgresql_using="hnsw"`, `postgresql_ops`) by comparing against
   `ix_job_versions_emb` in `0001_initial_schema.py` — autogenerate sometimes needs this nudged by hand.
3. Apply: `docker compose exec api alembic upgrade head`.
4. Sanity-check via `psql` that `external_jobs` exists with expected columns, and that
   `alembic downgrade -1` then `upgrade head` round-trips cleanly.

**Done when**: `external_jobs` exists in the dev DB, downgrade/upgrade cycle doesn't error.

---

## Step 3 — the extraction function: search → LLM → save

Mirrors two patterns already proven in this codebase, not new ones: `ai/jobs_ai.py`'s LLM-structured
extraction (`complete_json`), and `cli.py`'s `seed_demo` construct-and-commit pattern.

1. Add `tavily_api_key` (or chosen provider's name) to `backend/app/config.py`'s `Settings`, same style as
   `mistral_api_key` (empty-string default, graceful degradation). Add to `.env` (never commit the real
   key) and `.env.example` as a placeholder.
2. New module `backend/app/ai/external_jobs.py`:
   - `search_postings(query, max_results=5) -> list[dict]` — raw HTTP call (`httpx`, already used in
     `ai/llm.py`), returns normalized `{url, title, content}` dicts. Provider-specific parsing isolated here
     only, so swapping providers later only touches this function.
   - `extract_job(snippet) -> dict | None` — calls `complete_json("external_job_extract",
     "external_job_v1", system, user)`. **The system prompt is the whole anti-hallucination design**:
     return `null` for any field not clearly present, never invent a company/salary/skill. Returns `None`
     when the LLM isn't configured or fails — **skip the snippet, never fall back to a rule-based guess for
     this** (unlike CV extraction, there's no safe deterministic fallback for "what company is this").
   - `save_external_job(db, snippet_url, extracted) -> ExternalJob | None` — computes dedup key (step 5),
     checks for existing row, else constructs new `ExternalJob` (`unique_slug`, `embed()` from
     `ai/embeddings.py`), `db.add`, `db.flush`.
3. Wire into a CLI command first (`backend/app/cli.py`, existing `sub.add_parser` pattern):
   `python -m app.cli pull-external-jobs --query "..." --max-results 5`. CLI, not an HTTP endpoint — run by
   hand repeatedly while building, with visible `print()` output, before step 6's scheduling.

**Done when**: `docker compose exec api python -m app.cli pull-external-jobs --query "backend developer
Casablanca"` prints at least one new `external_jobs` row with real (not hallucinated) data matching step 1's
raw response.

---

## Step 4 — showing it to a candidate (the frontend branching)

Exactly three places:

1. **`backend/app/routers/public.py`**: `search()` (`/public/jobs`) adds a second query against
   `ExternalJob` (plain keyword filter on title/company_name/description for now — vector search for
   external jobs is later, don't conflate with the AI-search path on day one), merged into the same `items`
   list via the same dict shape plus `external_url`/`source_name`. Simplest correct merge: concat, sort by
   `published_at`/`fetched_at` descending, slice to page size — don't build true cross-table pagination yet.
2. **`frontend/components/JobCard.tsx`**: add `external_url?: string; source_name?: string` to `PublicJob`,
   one branch (link out + badge vs. verified checkmark). This alone makes external jobs show correctly on
   the homepage and `/jobs` for free — both already map `data.items` through `<JobCard>`.
3. **No detail page, no `ApplyPanel` changes.** Don't build `/jobs/[external-slug]` or a "preview" page —
   not needed, and it's exactly where a guest could get confused about applying through TalentMatch when
   they're not.

**Done when**: the step-3 row appears on `/jobs` and `/` with a "via Tavily" badge, clicking opens the real
URL in a new tab.

---

## Step 5 — de-duplication

**Dedup key**: normalize `source_url` (lowercase scheme+host+path, strip query/tracking params like
`utm_*`), `sha256` it, store in `ExternalJob.dedup_key` (unique constraint). Look up before inserting; if
found, upsert (`fetched_at`/`title`/`description`) rather than blind-insert.

Why URL-based, not fuzzy title/company matching: exact, cheap, avoids the harder "same job reposted
differently worded" problem — not worth solving for a first version. Known limitation: the same job on two
different sites will both appear. Acceptable for now.

**Done when**: running the same pull command twice produces zero new rows the second time, `fetched_at`
updates.

---

## Step 6 — scheduling it for real (Celery beat)

Why reuse existing beat instead of a separate cron: `backend/app/tasks.py` already has a `beat_schedule`
dict (`retention-purge`, `job-alerts` are the existing entries, ~lines 15-19) — the one place scheduled jobs
are declared in this codebase.

1. Add a Celery task wrapping step 3's save pipeline, same shape as existing tasks, reusing the `_run()`
   helper already wrapping DB session commit/rollback.
2. One `beat_schedule` entry, e.g. daily off-peak (`crontab(hour=4, minute=0)`, same spirit as
   `retention-purge`'s `hour=3`).
3. A small fixed list of query strings to start (a handful of common roles/cities) — not a dynamic
   per-category system yet.
4. Restart beat/worker, confirm via `docker compose logs -f beat worker` it fires (temporarily set to run
   every minute to see it quickly, then put the real daily schedule back).

**Done when**: the task executes without manual CLI invocation, a new row's `fetched_at` lines up with when
beat ran.

---

## Step 7 — Phase 2, optional, later: direct scraping of company career pages

**Do not start until steps 1-6 are solid.** When it's time: individual company career pages only, never
major job boards (that stays behind the search API, not up for revisiting). Always check `robots.txt` via
`urllib.robotparser` first, skip disallowed domains entirely. Per-domain rate limiting. Parse with
BeautifulSoup, feed through the exact same `extract_job()` from step 3 — no second extraction path. Same
dedup/save/schedule machinery — a second source feeding the same pipe, not a parallel feature.

---

## Smallest slice to prove the concept

1. Step 1 (raw curl).
2. Step 2 (migration) + bare-minimum step 3 functions, run once by hand via a throwaway Python REPL inside
   the container (`docker compose exec api python`), not even the CLI yet — just prove search → LLM → one
   saved row.
3. Minimal step 4 (JobCard branch + public.py merge) so that one row is visible on the homepage with a
   working external link.

Only after that works: rest of step 3 (CLI), dedup (step 5), beat scheduling (step 6) — polish on a proven
pipe, not prerequisites for proving it.

## Boss's decisions on the Architect's open questions

1. **Schema sign-off**: approved — `ExternalJob` as a separate table. Reasoning is sound (blast radius into
   scoring/audit/recruiter code if `Job` were extended instead).
2. **AI-search integration for external jobs**: approved deferring — plain keyword listing is enough for
   day one, don't conflate with the `mode=ai` semantic path yet.
3. **Query list for scheduled pulls**: not urgent now, revisit at step 6. Worth checking
   `evaluation.OCCUPATIONS` (already used by `seed_demo`) as a starting taxonomy instead of inventing a new
   list from scratch.

### Critical files
- backend/app/models.py
- backend/alembic/versions/0004_password_changed_at.py (migration style reference)
- backend/app/ai/llm.py (`complete_json` — reused, not rebuilt)
- backend/app/ai/jobs_ai.py (closest existing LLM structured-extraction pattern)
- backend/app/routers/public.py
- backend/app/tasks.py (beat schedule)
- backend/app/cli.py (CLI command pattern, `seed_demo` as construct-and-commit reference)
- frontend/components/JobCard.tsx
- frontend/app/jobs/page.tsx, frontend/app/page.tsx (no further change needed there)
