# TalentMatch (repo RH-TALENT) — instructions for Claude sessions

AI recruitment platform: FastAPI + SQLAlchemy/Alembic backend (`backend/app`), Next.js frontend (`frontend`),
Postgres+pgvector, Celery+Redis, Caddy, Docker Compose. Student PFA/PFE project (Yassine + Mehdi).
Multi-agent workflow notes live in `agents/` and `TASKS.md` (read `TASKS.md` first, log your session there).

## Standing rules (from the user — do not break)
- English only. French/Arabic are intentionally locked, not deleted; never "fix" missing translations.
- No company logos anywhere. Company name text only.
- No company-onboarding/marketing page unless explicitly ordered.
- Homepage minimal redesign applies to the public homepage only; don't change the shared `brand-*` token.
- No custom-trained ML or "showcase the eval framework" work just to impress. Only real product value.
- Never echo real API keys/passwords the user pastes; flag once. Scan diffs for secrets before committing.
- `.env`: never put inline `# comments` on value lines (Compose reads them literally).
- Three machines share one account (ASUS=Yassine, Mehdi's laptop, Linux VM=phone). Verify `whoami`/`hostname`
  before system-changing actions.
- Docker uses `COPY`, not bind mounts: code edits need `docker compose up -d --build <svc>` (or `docker cp`
  for quick tests, lost on container recreate). Files created only inside a container are ephemeral.
- Commit trailer: `Co-Authored-By: Claude <noreply@anthropic.com>`. Don't push to main/force-push.

## Feature in progress: external jobs (jobs found on the web, linked out, never applied-to on-platform)
Separate `ExternalJob` table (NOT `Job`: keeps them out of recruiter dashboards and scoring). Cards link to the
real URL with a "via <source>" badge; no detail page, no ApplyPanel changes.

**Phase 1 — DONE**: Tavily search -> `extract_job()` (LLM, anti-hallucination prompt) -> `save_external_job()`
(dedup on sha256 of URL). Code: `backend/app/ai/external_jobs.py`, CLI `pull-external-jobs`, Celery beat daily
04:00 (`tasks.py`, 13 queries), merged into `/public/jobs`, `JobCard.tsx` branch. Plans:
`agents/reports/architect-plan-2026-12-13-external-jobs.md`.
Tavily now gets `exclude_domains=SCRAPE_TARGET_DOMAINS` (added, NOT yet deployed/tested).

**Phase 2 update 2026-12-19**: joblia.ma + stagiaires.ma now run daily via Celery beat (`ai/scrape_runner.py`, task
`app.tasks.scrape_site`, CLI `tm scrape-run`), health in the admin "External jobs" tab, cross-site dedup, expiry
(report `agents/reports/dev-2026-12-19-daily-scraping.md`). Still open: Anapec/Mjobs from a home network, courtesy e-mail
to the two sites, Tavily blocklist. Next phase (bge-m3, AI interview, ML model, email automation): see
`agents/reports/architect-plan-2026-12-19-bge-m3-and-ai-interview.md` and the decisions at the end of that file's thread
(recruiter-triggered interview invites only, interview weight cap 0.20, real Mistral for the LLM).
Run backend tests with `scripts/test-backend.sh` (uses the compose Postgres test DB, no rebuild).

**Update 2026-12-20 (evening)**: bge-m3 is live (report `agents/reports/dev-2026-12-20-bge-m3-switch.md`). The LLM is now hybrid: local Ollama `phi3-tm` limited by `LLM_KINDS` to question wording and external-job extraction; no paid API key is configured (never use a paid key for tests/bulk jobs without asking; the user was billed ~3M tokens by OpenAI). Real Mistral later = edit 3 `.env` lines and empty `LLM_KINDS`. External jobs are a SEPARATE section (`/external-jobs`, `/public/external-jobs*`): never merge them back into `/jobs`. ML v2 on bge-m3 is current (retrain: `tm train-answer-model`, needs the embed container).
**Update 2026-12-20**: AI interview v0 (recruiter-triggered, EN/FR) and the answer-quality ML model v1 are built and
deployed (migration 0007). Code: `backend/app/ai/interview*.py`, `interview_service.py`, `backend/app/ml/` (retrain with
`tm train-answer-model`; labels are synthetic, see `agents/reports/dev-2026-12-20-ai-interview-and-ml-model.md`). Still open:
bge-m3 container + re-embed + recalibration, real Mistral key, e-mail automation.

**Phase 2 — IN PROGRESS (older notes).** Reality check (2026-12-14, `agents/reports/scraping-feasibility-2026-12-14.md`): of the 5
planned sites NONE is scrapeable (ReKrute WAF/robots, Emploi.ma Cloudflare, MarocAnnonces robots Disallow, Anapec/Mjobs
unreachable from cloud, retry from home). joblia.ma (internships/PFE) works: `scrape_joblia()` in `ai/scraping.py`
(JSON-LD, no LLM), CLI `scrape-joblia --max-jobs 300`. Still to do for Joblia: daily Celery task, expiry, admin health,
ToS review. Original plan below, adapt it to Joblia-type sites (schema.org JobPosting JSON-LD first): Full plan:
`agents/reports/architect-plan-2026-12-14-external-jobs-phase2-scraping.md`. Agreed refinements:
1. Fix shipped bugs first: normalize `contract_type` to schema vocabulary (`permanent`, `fixed_term`,
   `internship`, `apprenticeship`, `freelance`, ...; French "CDI/Temps plein/Stage..." -> mapped, unknown -> "");
   dedup key must also strip tracking params (`utm_*`).
2. Before any scraper code: check `robots.txt` AND whether listings exist in raw HTML (JS-rendered sites would
   need a headless browser) for ReKrute, Emploi.ma, Anapec.org, MarocAnnonces, Mjobs.ma. Drop sites that fail.
3. Build ONE site end to end first (`backend/app/ai/scraping.py`: `robots_allowed`, `fetch_page_text`, per-site
   `list_job_urls_<site>`), add `beautifulsoup4` to `backend/pyproject.toml`, rebuild image. Save one real HTML
   page per site as a fixture and add a pytest for its parser.
4. Extraction cost ladder: CSS selectors (free) -> `ai/skills.py taxonomy().find_in_text()` for skills (free) ->
   LLM only for fields still missing. Reuse `save_external_job()`.
5. Cross-source dedup: second key from fold(title+company+city) within ~14 days (use `ai/textutil.fold`).
6. Staleness: set `status="expired"` for rows not re-seen in 30 days; confirm `/public/jobs` filters
   `status == "active"`.
7. Schedule: ONE daily beat task that scrapes ONE site per day (`SITES[date.today().toordinal() % len(SITES)]`),
   deep pagination until an empty page (safety cap ~500), polite delay per domain, honest User-Agent, timeouts,
   Celery `time_limit` well under 1h (task_acks_late + Redis redelivery would otherwise re-run it).
8. Health: record a per-site run row (jobs found, CSS-ok count, LLM-fallback count); surface in the existing
   admin router (`backend/app/routers/admin.py`); spike in fallback rate or 0 jobs = site layout changed.
9. Run descriptions through the existing PII redaction before saving (scraped contact details).
10. Tavily source quality: start with a MANUAL `exclude_domains` blocklist (trabajo.org, expertini.com,
    crawljobs.com looked low-value). Auto-scoring (`SourceStat` good/bad counts) is later, and must NOT count
    failures when the LLM itself was down. Known-good domains (Indeed, LinkedIn, Bayt) are exempt from exclusion.
    Do not use Tavily `include_domains` (it hard-restricts results).
11. Volume is a dial, not a fixed number: generate queries from `evaluation.OCCUPATIONS` x cities, make
    `max_results`/query list settings-driven, fan queries out as separate Celery tasks if the list grows.
12. Open product question for the user: show internal (recruiter) jobs first / separate section so external
    listings don't bury the core product. Ask before changing `/jobs` ordering.

## How to work
Work in small verified steps, test against the running stack, update `TASKS.md`, write a short report to
`agents/reports/`. Don't run the broader improvement loop unless asked. When unsure, ask the user.
