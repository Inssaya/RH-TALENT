# Plan: Phase 2 — direct scraping of 5 Moroccan job sites

By: the Architect. Date: 2026-12-14. Audience: the user, building this hands-on with the Boss teaching,
not an autonomous Dev agent. Builds on `agents/reports/architect-plan-2026-12-13-external-jobs.md` (Phase 1,
complete: `search_postings`/`extract_job`/`save_external_job`, CLI, frontend branch, Celery beat @ 4am daily).

**Nothing here replaces Phase 1.** This is a second, independent source feeding the exact same
`external_jobs` table, through a parallel beat schedule. Phase 1 keeps running unchanged.

Each numbered step is independently testable before moving to the next.

## Site decision (Boss/user approved: primary sources, not aggregators)

Five sites, chosen to be *primary* postings (real employers/recruiters publishing directly) rather than
sites that are themselves aggregators of other sites — scraping an aggregator means re-scraping data we
could get cleaner elsewhere, and aggregators have the strongest anti-bot defenses since the data *is* their
product:

1. **ReKrute.com** 2. **Emploi.ma** 3. **Anapec.org** (Moroccan national employment agency — public,
   government-run, lowest legal/ToS risk of the five) 4. **MarocAnnonces** 5. **Mjobs.ma**

`robots.txt` gets checked per-site in Step 1 regardless — this list is a starting point, not a guarantee
any given site is actually scrapeable. A site that disallows the paths we need gets dropped, not forced.

---

## Step 1 — shared `robots_allowed(url) -> bool` helper

Why first, same reasoning as Phase 1's step 1: find out what's actually allowed before writing a single
line of per-site scraping code.

1. New function in `backend/app/ai/scraping.py` (new module — keeps Phase 2 code physically separate from
   Phase 1's `external_jobs.py`, even though they'll share functions later):
   ```python
   from urllib.robotparser import RobotFileParser
   from urllib.parse import urlparse

   def robots_allowed(url: str, user_agent: str = "TalentMatchBot") -> bool:
       parsed = urlparse(url)
       rp = RobotFileParser()
       rp.set_url(f"{parsed.scheme}://{parsed.netloc}/robots.txt")
       rp.read()
       return rp.can_fetch(user_agent, url)
   ```
2. By hand, for each of the 5 sites: check `https://<site>/robots.txt` directly in a browser first (fast,
   visual), then confirm `robots_allowed()` agrees, on both a listing/search URL and a sample job-detail URL
   for that site (some sites allow one path and disallow another).
3. Drop any site that disallows the paths this feature needs. Don't argue with `robots.txt` — skip and move
   on, there are still sites left in the list of 5.

**Done when**: for each surviving site, `robots_allowed()` returns `True` on both a listing URL and a
job-detail URL, confirmed against what you saw by eye in `robots.txt`.

---

## Step 2 — shared `fetch_page_text(url) -> str` helper

Also in `backend/app/ai/scraping.py`. Used by every site, written once.

1. New dependency: **`beautifulsoup4`** (not yet in `backend/pyproject.toml` — add it under
   `dependencies`, same list `httpx`/`pgvector`/etc. live in). Needs a full `docker compose up -d --build`
   after adding, not a `docker cp` — new dependencies must be installed inside the image, a running
   container can't pick them up by copying a `.py` file.
2. ```python
   import httpx
   from bs4 import BeautifulSoup

   HEADERS = {"User-Agent": "TalentMatchBot/1.0 (+https://<your-domain>; student PFA project)"}

   def fetch_page_text(url: str) -> str:
       r = httpx.get(url, headers=HEADERS, timeout=20, follow_redirects=True)
       r.raise_for_status()
       soup = BeautifulSoup(r.text, "html.parser")
       for tag in soup(["script", "style", "nav", "footer"]):
           tag.decompose()
       return soup.get_text(separator="\n", strip=True)
   ```
   - Honest `User-Agent` naming the bot and giving a contact point — many sites block the default
     `python-httpx/...` agent outright; an honest, identifiable one is both more likely to work and more
     courteous.
   - `timeout=20` — same discipline as `search_postings` in Phase 1: never let one slow page hang the whole
     scheduled run.
   - Strips `<script>`/`<style>`/`<nav>`/`<footer>` before extracting text — without this, page text is
     full of menu links and tracking-script junk that pollutes extraction (Step 4).
3. Test by hand against one real job-detail URL per surviving site — confirm the returned text is readable
   job content, not garbage.

**Done when**: `fetch_page_text()` returns clean, readable text for a real job page on every surviving site.

---

## Step 3 — per-site `list_job_urls_<site>(query) -> list[str]`

**The only genuinely site-specific code in this whole phase.** Everything upstream (robots check, fetch) and
downstream (extraction, dedup, save) is shared. Build and prove **one site first**, don't write all 5 blind.

1. Pick the site most likely to have simple, stable markup (ReKrute is the natural first — well-known,
   structured listings). Open its search-results page in the browser, inspect the HTML, find the CSS
   selector/pattern that marks a job-listing link.
2. `backend/app/ai/scraping.py`:
   ```python
   def list_job_urls_rekrute(query: str, max_results: int = 10) -> list[str]:
       text = fetch_page_text(...)  # won't actually work here — this step needs raw HTML, not
       ...                          # stripped text; fetch the search page directly with httpx,
                                     # parse with BeautifulSoup, pull href attributes matching the
                                     # job-link pattern you found by inspecting the page.
   ```
   (Real implementation needs the raw `BeautifulSoup` object, not `fetch_page_text`'s stripped output —
   `fetch_page_text` is for reading a job *page*, this step is for finding links on a *listing* page. Two
   different needs, don't conflate them into one function.)
3. Cap `max_results` low (10) — this is a politeness + cost control, not just a nicety: fewer requests per
   run, fewer LLM fallback calls in Step 4, less load on someone else's server.
4. Repeat for each surviving site, one at a time, testing each against the live site before moving to the
   next. Expect this to be the slowest step — every site's markup is different, there's no shortcut.

**Done when**: for each surviving site, the function returns a list of real, working job-detail URLs for a
given query.

---

## Step 4 — extraction: cost ladder, cheapest method first

This is the part that makes Phase 2 cheaper and more reliable than Phase 1, not just a second copy of it.
Phase 1 had no choice but to lean on the LLM — a Tavily snippet has no structure. Phase 2 controls the raw
HTML, so most fields can be read directly instead of guessed by a model.

Order, per scraped job:

1. **CSS selectors (free, instant, per-site)** — alongside each `list_job_urls_<site>()`, a matching
   `_parse_rekrute(soup) -> dict` that pulls `title`/`company_name`/`city`/`contract_type` directly from
   known element classes/ids on that site's job-detail page. Either the selector matches or it returns
   `None` for that field — no guessing, no hallucination risk, because nothing is being inferred.
2. **Taxonomy keyword matching (free, instant, shared)** — `skills.taxonomy().find_in_text(raw_page_text)`
   for the `skills` field, same as already agreed for Phase 1's `extract_job()`. Works identically here.
3. **LLM fallback (costs money, only when needed)** — reuse `external_jobs.extract_job()` from Phase 1
   unchanged, but only call it for fields steps 1-2 left empty, not the whole object. E.g. if the CSS
   selector couldn't find `city` (some sites bury it in free text), send just that page's text through
   `extract_job()` and take only the `city` field from the result, keep everything CSS/taxonomy already
   found.

Net effect: a job from a site whose selectors work cleanly costs **zero** LLM calls. A job from a site with
awkward markup costs a **partial** LLM call (cheaper prompt, since most fields are already filled in and
don't need to be re-asked for) instead of a full one. This is the direct fix for "more smart, faster, lower
LLM cost" raised earlier.

**Done when**: for the first working site, a full job posting gets built with mostly-CSS fields, and you can
see in the logs/output whether the LLM fallback fired 0 times, confirming the ladder is actually working
instead of silently falling through to the LLM every time.

---

## Step 5 — save, reusing Phase 1's pipeline + cross-source dedup

1. Feed the Step 4 result into `save_external_job()` from `backend/app/ai/external_jobs.py` **unchanged** —
   it doesn't know or care whether the data came from Tavily or direct scraping, same table either way.
2. **New**: cross-source fuzzy dedup, since this is now a real problem Phase 1 alone didn't have (same job
   posted on both ReKrute and Anapec will have two different URLs, so the existing `dedup_key` — a hash of
   the URL — won't catch it). Add one check in `save_external_job()` before inserting: normalize
   `fold(title) + fold(company_name) + fold(city)` into a second lookup key, check for an existing row with
   that combination saved in roughly the last 14 days, skip the insert if found (keep the first one seen,
   update its `fetched_at`). Reuse `fold()` from `ai/textutil.py` — same normalization already used by
   `skills.py`'s taxonomy matching, don't invent a second one.

**Done when**: scraping the same real job from two different sites in the same run (or across runs) produces
only one row, not two.

---

## Step 6 — staleness: expiring dead listings

Not in Phase 1's plan, and Phase 1 doesn't need it yet (Tavily re-surfaces live listings naturally since a
taken-down posting stops showing up in search results). Direct scraping has no such self-correction — once
saved, a row sits there forever even after the original posting is taken down, and a candidate clicking
"Apply" months later hits a dead page. That's a real trust problem for the product, not a cosmetic one.

1. Reuse the `status` field already on `ExternalJob` (currently always `"active"`).
2. Simplest fix, no extra scraping needed: a small Celery task (or folded into Step 7's task, your call)
   that runs daily and sets `status = "expired"` on any `ExternalJob` row whose `fetched_at` is older than
   30 days and hasn't been re-seen since. A job still genuinely live gets re-scraped and its `fetched_at`
   refreshed by the normal pipeline (Step 5's upsert-on-dedup-match already does this) — so only truly
   stale/removed postings age out.
3. `public.py`'s merge query (already built in Phase 1) should filter `status == "active"` — confirm it
   does; if it doesn't yet, that's a one-line fix, not a new feature.

**Done when**: a manually-backdated test row (`fetched_at` set to 40 days ago) disappears from `/jobs`
after the expiry task runs, without needing a server restart.

---

## Step 7 — scheduling (separate, lower-frequency beat entry)

Direct scraping is more invasive than an API call — hitting real servers directly, not a search index.
Lower frequency than Phase 1's daily Tavily pull is the right default, not just "reuse the same schedule."

1. New Celery task in `backend/app/tasks.py`, same `_run()` wrapper pattern as every existing task.
2. Loop over the 5 (or fewer, post-Step-1) surviving sites, each in its own try/except — one site's
   markup breaking shouldn't take down the other 4, same discipline as Phase 1's per-query try/except.
3. `beat_schedule` entry at a lower cadence — e.g. twice a week (`crontab(day_of_week="1,4", hour=5,
   minute=0)`) rather than daily, both out of politeness to the 5 sites and because this task is inherently
   slower (real page fetches, not one API round-trip).
4. Fold Step 6's expiry check into the same task or its own daily entry — either is fine, just don't forget
   it exists.

**Done when**: the task runs on schedule without manual CLI invocation, new rows appear with `source_name`
set to the real site (not "via Tavily"), and a second consecutive run doesn't duplicate anything already
saved (Step 5) or re-save anything already expired (Step 6).

---

## Known risks — explicit, not hidden in the steps above

- **Site blocking us.** No delay between requests to the same domain risks an IP ban — a failure mode that
  doesn't recover on its own. Not fully solved in this plan; a minimum fix (one `time.sleep()` between
  requests to the same domain inside Step 3's loop) should land before Step 7 schedules this for real,
  even though it's not written as its own step.
- **Silent breakage on site redesign.** A CSS selector that starts returning nothing doesn't raise an
  error, it just produces empty fields forever until someone happens to check. No monitoring is being built
  for this now — flagged as a known gap, not solved, because building alerting infrastructure for a 5-site
  student project is disproportionate. Revisit if it actually happens.
- **`robots.txt` is necessary, not sufficient.** A site's Terms of Service can still prohibit scraping even
  where `robots.txt` allows crawling the path. Low real-world stakes for a student PFA scraping public job
  listings at low volume, but worth knowing this plan only checks the technical signal, not the legal one.
- **Maintenance cost.** Every site-specific CSS selector is a small amount of code that can silently rot.
  This is the accepted tradeoff for "free instead of LLM-cost" extraction — not a flaw to fix, a cost to
  know about going in.

### Critical files
- backend/app/ai/scraping.py (new — Phase 2's module, mirrors `ai/external_jobs.py`'s shape)
- backend/app/ai/external_jobs.py (Phase 1 — `extract_job`/`save_external_job` reused, not duplicated)
- backend/app/ai/skills.py (`taxonomy().find_in_text()` — reused, not duplicated)
- backend/app/ai/textutil.py (`fold()` — reused for Step 5's cross-source dedup key)
- backend/app/models.py (`ExternalJob.status`, already exists — reused in Step 6, no migration needed)
- backend/app/routers/public.py (confirm `status == "active"` filter — Step 6)
- backend/app/tasks.py (new beat entry, separate from Phase 1's)
- backend/pyproject.toml (new dependency: `beautifulsoup4`)
