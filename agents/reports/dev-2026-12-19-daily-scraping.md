# Daily scraping of joblia.ma and stagiaires.ma (step 1)

Date: 2026-12-19. Machine: ASUS (yassine). Branch `claude/wonderful-maxwell-uhloge`.

## Terms-of-use check (read on 2026-12-19, not legal advice)
- **joblia.ma** (`/conditions-utilisation/`, `/mentions-legales/`): no clause against automated access. Users must not
  "collect the site's information to send unsolicited messages" (we do not). Joblia's own texts, logo, layout and tools may not be
  reproduced without written consent; the **offers belong to the hiring companies** ("le contenu de chaque offre relève de l'entreprise").
  robots.txt allows `*` except `/wp-admin/`.
- **stagiaires.ma**: no general terms of use. The only legal text is the payment terms (CGV, payment services) and a privacy policy.
  robots.txt allows everything except `/api/` and query-string URLs, Crawl-delay 1, and the site publishes offer sitemaps.
- **What we do to stay on the safe side**: honest bot User-Agent, robots.txt checked fail-closed, >= 3 s between requests, at most 150 *new*
  offers per site per day, no re-fetch of known offers, only title / company / city / short redacted excerpt (<= 600 chars), a "via <source>"
  badge and a link to the original page, no logos.
- **Recommendation (your call, I sent nothing)**: send a short courtesy e-mail to contact@joblia.ma and to stagiaires.ma asking
  for written OK. A "yes" removes the only grey area (the excerpts).

## What was built
| Piece | Where |
|---|---|
| Daily runner: discover URLs -> refresh known (one UPDATE, no fetch) -> fetch only new offers (cap) -> record -> expire stale | `backend/app/ai/scrape_runner.py` |
| Celery task `app.tasks.scrape_site`, soft/hard limit 40/45 min; beat 04:30 joblia, 05:15 stagiaires (UTC) | `backend/app/tasks.py` |
| CLI `tm scrape-run --site joblia|stagiaires|all [--max-new N]` | `backend/app/cli.py` |
| Health table `scrape_runs` + `external_jobs.last_seen_at` + `external_jobs.content_key` (migration 0006) | `models.py`, `alembic/versions/0006_*` |
| Cross-site duplicate: same fold(title+company+city) seen in the last 14 days is saved once | `external_jobs.save_external_job` |
| Expiry: scraped sources not seen for 30 days -> `expired`; web-search finds 60 days; offers past `validThrough` -> `closed` (never revived) | `external_jobs.expire_stale_external_jobs` |
| Admin tab "External jobs": stock per source, latest run per site, warning when a site returns 0 URLs or > 20% of pages unreadable | `routers/admin.py` `/admin/sources`, `frontend/app/admin/page.tsx` |
| Volume dial: `SCRAPE_MAX_NEW_PER_RUN` (150), `SCRAPE_DELAY_S` (3.0), `SCRAPE_TIME_BUDGET_S` (1800) | `config.py` |

## Why it is cheap and stable
No LLM anywhere (JSON-LD). After the first day a run fetches only what is new: for joblia that is ~1 listing page plus a few details,
for stagiaires 2 sitemap files plus the new offers. A layout change does not crash anything: the run is recorded as `warn`/`failed`.

## Tests
`backend/tests/test_scrape_runner.py` (7): save then no refetch next day, volume dial, blocked site -> `failed` row not an exception,
layout change -> `warn`, stagiaires sitemap URL == saved URL and closed offers never refetched/revived, cross-site duplicate, expiry windows.
Full suite: 139 passed (`scripts/test-backend.sh`).

## Also changed
`backend/Dockerfile`: dependencies are installed in their own layer (keyed on pyproject only), so a code change rebuilds in seconds.

## Not done / open
Anapec and Mjobs still unchecked from a home network. An e-mail alert for a failed run is not built; the admin tab is the alert.
