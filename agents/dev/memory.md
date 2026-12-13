# Senior Engineer (dev) — running memory

## Container rebuild gotcha
`api`/`worker`/`beat` are built from `backend/Dockerfile` with **no bind mount** of the repo. Any backend
code change needs `docker compose up -d --build api worker beat` before it's live in the container — this
took ~3-4 min each time (pip install). Check `docker inspect pfa5-api-1 -f '{{.Created}}'` to confirm the
container actually got recreated (status can still say "Up N minutes" on the *old* container while a build
runs in the background).

## Running the backend test suite inside Docker
The `api` image does **not** include `pytest` (Dockerfile only installs `.[ocr,s3]`, not `.[dev]`) and does
**not** copy `backend/tests/` in. To run tests against the live stack:
```
docker cp backend/tests pfa5-api-1:/srv/tests
docker compose exec api python -m pip install --user pytest
docker compose exec -e TEST_DATABASE_URL="postgresql+psycopg://talentmatch:<POSTGRES_PASSWORD from .env>@db:5432/talentmatch_test" api \
  sh -c 'cd /srv && PATH=/home/app/.local/bin:$PATH python -m pytest -q'
```
Note: `db` (compose service name), not `localhost` — the container network isn't the host's. The
`talentmatch_test` database doesn't exist by default either; create it once with
`docker compose exec db psql -U talentmatch -d talentmatch -c "CREATE DATABASE talentmatch_test;"`.
`docker compose exec -w /srv ...` fails ("Cwd must be an absolute path") on this compose version — use
`sh -c 'cd /srv && ...'` instead.

## Task 1 — 2FA made opt-in (done, verified)
Single-source-of-truth change: `backend/app/deps.py::totp_required()` now always returns `False` (kept the
function, docstring explains the 2026-11-30 product decision). Everything else (the 403 gate in
`current_user()`, the `totp_setup_required` field in `/auth/me` and on register/login, the frontend forced
redirect to `/security` and the "mandatory" banner) is downstream of that one function — no other code
changes were needed. Rewrote 3 tests in `backend/tests/test_security.py` that asserted the old
lock-out behavior into tests asserting the new opt-in behavior (same `enroll_totp()` helper, same
login-requires-code-once-enabled assertions — that part is unchanged). Full suite: 83 passed. Also fixed a
stale README.md paragraph that documented the old mandatory behavior.

## Task 2 — CV dataset seeding (done, verified)
Added `seed-cv-accounts` subcommand to `backend/app/cli.py` (mirrors `seed_demo`/`bootstrap`: builds `User`
rows directly via the ORM session, bypasses `/api/auth/register`'s 5/hour rate limit entirely). Reads
`<dir>/accounts.csv` (default `--dir /tmp/cv-dataset`) + the matching PDF per row, and for each one mirrors
`candidate.upload_cv()`: `services.store_document()` → `services.parse_stored()` →
`ai.extraction.extract_profile()` → `ai.embeddings.embed(profile_text(...))` → `CandidateProfile`. Idempotent
on email (skips existing). Fixed test password for all 100 accounts — see `agents/dev/credentials.secret.md`
(do not repeat it here; this file isn't covered by the secret-gitignore pattern).

Ran against the real 100-CV dataset: **100 created, 0 skipped, 0 failed** on first run; **100 skipped, 0
created** on a second run (idempotency confirmed).

Caveat worth knowing: `MISTRAL_API_KEY` is empty in this local `.env`, so `extract_profile()` runs in
*degraded* (rule-based, no LLM) mode for every one of these 100 CVs — same as it would for any real upload
in this environment. Skills extraction is solid and specialty-appropriate (checked NLP, finance, and
cybersecurity profiles — skills lists matched the person's actual speciality). The `title` field consistently
comes out as `"C O N T A C T"` for this CV template (a letter-spaced decorative section heading the
regex-based extractor picks up instead of the real job title) — a pre-existing limitation of degraded-mode
extraction, not something this script introduced, but worth knowing if profile "title" fields look odd in
the UI for these 100 accounts.

Container filesystem note confirmed as described: had to `docker cp` the dataset into `pfa5-api-1:/tmp/cv-dataset`
after every rebuild (container's /tmp doesn't survive a rebuild) before running the command again.

## Task 3 — Nav split + Phase A (done, verified; full writeup in `agents/reports/dev-2026-12-07-nav-split.md`)
`Header.tsx` is now a thin `usePathname()`-based selector mounting one of four full, separate nav
components (`frontend/components/nav/{PublicNav,CandidateNav,RecruiterNav,AdminNav}.tsx` +
`LanguageSelect.tsx`) — no shared file with role `if/else` left. Key rule: every path except the 7
`useGuard`-gated pages and `/account`/`/security` always gets `PublicNav`, **even when `user` is
truthy** — that was the actual bug the user was upset about (logged-in recruiter seeing their own nav on
public pages). `useGuard` itself (`components/ui.tsx`) was not touched.

Verification gotcha worth remembering: `curl` on an SSR page cannot see the logged-in-vs-guest nav
difference — `Providers.tsx`'s `user` state starts `undefined` server-side and the account section of
every nav renders `null` until client hydration's `/auth/me` fetch resolves. Raw HTML always looks like
"guest". Use the `browser-automation` skill with a `--script` file (real headless browser, persists
cookies across steps in one session) to actually log in and check rendered header text — that's the only
way to verify this family of change. Demo recruiter creds: `recruteur1@demo.example.org` /
`demo-password-2026`. Seeded CV-dataset candidate creds are in `agents/dev/credentials.secret.md`
(`yassirbenali@example.com` / that file's shared password) — convenient existing candidate account, no
need to `/register` a fresh one for quick checks.

Also confirmed again: `docker compose up -d --build web` recreated `api` too even though only frontend
files changed — compose decided the api image needed rebuilding too (unclear exact trigger, didn't
investigate since it built fine and came up healthy; flagging in case it recurs and is worth digging into
later).

## Task 4 — Candidate KPIs / Phase E (done, verified; full writeup in `agents/reports/dev-2026-12-07-candidate-kpis.md`)
New `GET /candidate/stats?months=6` in `backend/app/routers/candidate.py`, reusing `services.candidate_status()`
to bucket into the same `in_review`/`interview`/`retained`/`not_retained`/`withdrawn` vocabulary the
candidate already sees elsewhere (no new status labels invented). "Accepted" = `hired` only, per the Boss's
ruling — turned out to need zero extra logic since `candidate_status()` already buckets `hired` alone into
`"retained"` (an `offer` stays under `"interview"`). `by_month` is server-zero-filled for the window so the
frontend never has to handle gaps. Frontend: new "My activity" section in `frontend/app/candidate/page.tsx`
(4 stat cards + a status breakdown + a zero-dependency inline SVG sparkline), reusing `ui.tsx`'s `Bar` via
one new optional `display` prop (backward compatible — its two existing callers don't pass it, so they keep
showing `%`).

Gotcha repeated from Task 3, worse this time: running `docker compose up -d --build web` by itself (after
an earlier combined `up -d --build api web`) left `api`/`worker`/`beat` stuck `Dead`/`Created` instead of
auto-recovering — had to `docker compose up -d api worker beat` explicitly to bring the whole stack back
healthy. If a web-only rebuild is ever needed again, immediately check `docker compose ps -a` for
`Dead`/`Created` entries on the *other* services afterward, don't assume they're still fine just because
you didn't touch their Dockerfiles.

Verification pattern that worked well for a KPI endpoint: find/create a seeded account with real data
(`yassirbenali@example.com` / `<redacted, see agents/dev/credentials.secret.md>`, already had 1 application; added 2 more via one-click
`POST /candidate/apply/{slug}`), hand-compute the expected aggregation from a direct `psql` query, call the
new endpoint, diff the two, *then* check the browser renders the same numbers. Caught nothing wrong this
time, but it's the only way to actually trust an aggregation endpoint rather than just "it didn't 500."

## Task 5 — AI search (Phase C1+C2) + guest-apply CV-only confirm flow (Phase D) (done, verified; full
writeup in `agents/reports/dev-2026-12-07-search-and-guest-apply.md`)
`GET /public/jobs` gained `mode` param: `mode=ai` + non-empty `q` embeds the query with the existing
`ai.embeddings.embed()` (works with the default `"hash"` provider, no LLM needed) and orders by
`JobVersion.embedding.cosine_distance(...)` — exact same pattern as `matching.recommend_jobs`. Falls back to
the pre-existing `ILIKE` branch otherwise. Verified for real: `q=data engineering job in Casablanca` with
`mode=ai` returns Data Engineer/Data Scientist jobs at the top (genuinely relevant), while the same query
through the plain `ILIKE` path (`mode` omitted) returns **0** results — natural-language phrasing never
substring-matches anything. Good concrete proof AI search isn't a no-op.

New `POST /public/jobs/{slug}/extract-cv` (Phase D, Option A per Architect): parses a CV **in memory only**
(`parsing.sniff` → `services.antivirus` → `parsing.parse_document` → `ai.extraction.extract_profile`), no
`Document` row, no `storage.put`. Rate-limited 5/hour/IP via the existing `ratelimit.hit()`, Turnstile-gated
(no-op locally since `TURNSTILE_SECRET` is empty in this env). Returns `{full_name, email, phone}` — note
these three fields are **always rule-based regex** inside `extract_profile`, never the LLM (the LLM prompt
in `ai/extraction.py` doesn't even ask for them) — so a real LLM key being configured does NOT change
extract-cv's name/email/phone quality, only the skills/experience/title/summary fields a candidate would see
later on their actual profile.

`ApplyPanel.tsx`'s guest (`!user`) branch is now two steps: file input + "Analyze my CV" → preview form
(editable full_name/email/phone, defaulted from the response) + consent + "Send my application" → same
`POST /public/jobs/{slug}/apply` as before, resending the **same held `File` object** from step 1 (component
state, not re-picked). `/apply` itself is untouched. One known limitation, not fixed (out of scope, and
moot locally since Turnstile is unconfigured): the single Turnstile widget is mounted once for the whole
panel and its token is reused for both the `extract-cv` call and the `apply` call — real Cloudflare tokens
are single-use, so if Turnstile is ever actually turned on in this environment, step 2's `apply` call would
need its own fresh widget/token (not just the carried-over one). Flag this if `TURNSTILE_SECRET`/the site
key ever gets set.

Verified against real seeded data: of the `ai-agri__*` CVs in `seed-data/my-portfolio-showcase/cv-dataset/`,
three in a row extracted to `{"full_name":"","email":"","phone":""}` — turned out to be a genuine property
of those specific files (checked `parsing.parse_document` output directly: no `@` anywhere in the extracted
text at all), not a bug in the new endpoint. Other CVs in the same dataset (`ai-rl__amine-lamrani...`,
`finance-vc__nissrine-bouabid...`) extracted full name/email/phone correctly, and `llm_calls` table rows
confirmed `cv_extract` ran with `model=gpt-4o-mini, ok=true, degraded=false` — the OpenAI key genuinely is
live and used. Full end-to-end guest flow (extract-cv → apply with the same file) produced a real scored
`Application` + working tracking link. Rate limit (5/hour/IP) also empirically confirmed: the 4th/5th+ calls
in a quick loop correctly got `429 Too many attempts`.

Frontend: new `frontend/components/SearchBox.tsx`, client component, 3-mode segmented control (`role="tab"`
in the accessibility tree — if scripting a browser-automation check against it, match on `tab "..."`, not
`button "..."`). Homepage hero (`frontend/app/page.tsx`) now leads with the headline then this component
immediately; "For job seekers" cards and "Latest jobs" grid unchanged below it. "Search by CV" mode's
backend (Architect's C3) is explicitly out of scope this round (Boss said skip C3/C4) — its UI exists (file
picker + button) but submission just shows an inline "coming soon" message, no fake request sent.
No company-logo markup added anywhere (Boss's scope-change: name + verified-checkmark only) — confirmed via
browser automation `jobCardImgCount: 0` on the rendered homepage.

Full rebuild+test loop this round took unusually long (~35-40 min wall clock for `docker compose up -d
--build api worker beat web` to actually finish) — the first foreground attempt silently moved to
background after the tool's 180s cap, and polling `docker images <name> --format {{.CreatedSince}}` for a
value other than the pre-existing one is a reliable way to detect "the new image actually landed" without
reading the (possibly empty-until-flushed) build-log file. Containers go through a `Dead`/`Created`
transitional state for a bit while compose swaps them — don't read `Up`/`Dead` at that exact moment as a
final verdict, just wait for `Up ... (healthy)` to settle.

## Task 6 — Jobzyn-inspired hero/search visual redesign (done, verified; full writeup in
`agents/reports/dev-2026-12-07-visual-redesign.md`)
Pure CSS/structure task, no backend touch. Key reusable facts for next time:
- This repo's `tailwind.config.js` doesn't exist — Tailwind v4, theme tokens (`--color-brand-600` etc.)
  live in `frontend/app/globals.css` under `@theme`. Plain non-utility CSS classes (like the new
  `.bg-dot-grid` dotted-background class) can just be added as normal CSS in that same file outside the
  `@utility` blocks — no need to fight Tailwind's utility-matching for one-off background patterns.
- `translate(locale, key, vars)` (`lib/i18n.ts`) returns `key` unchanged whenever `locale === "en"`
  (always true right now) and falls back to `key` for fr/ar too if the fragment isn't in the dict — so
  splitting a previously-one-`t()`-call sentence into multiple smaller `t()` calls (e.g. to wrap one word
  in a colored `<span>`) is always safe, never a translation regression, and doesn't require touching
  `dict.fr.ts`/`dict.ar.ts`.
- New `frontend/components/icons.tsx` now holds this project's whole small inline-SVG icon set (search,
  upload, sliders/filter, arrow, and ~8 category icons) — reuse these instead of adding new one-off SVGs
  or an icon package next time something needs a small icon.
- Verified with the `browser-automation` skill end-to-end (screenshot + scripted tab clicks), not just a
  clean `docker compose up -d --build web`. One gotcha hit while scripting: clicking two tabs back-to-back
  in a single script occasionally produced a screenshot that still showed the *previous* tab's content
  (stale ref/race, not a real app bug) — re-ran as two separate single-click checks and both tabs switched
  correctly; if a scripted multi-click browser check ever shows a tab/panel that didn't visually update,
  don't assume it's a real bug before re-testing the one click in isolation.
- Noticed but did not investigate (out of scope for a visual task): homepage "Latest jobs" showed "No job
  is published yet." during this verification pass, worth the Boss/Tester checking seed/publish state.

## Task 7 — Minimal-homepage course correction (done, verified; full writeup in
`agents/reports/dev-2026-12-07-minimal-homepage.md`)
The user rejected Task 6's busier Jobzyn-style direction partway through and gave new, specific rules:
minimal words/colors/steps, no blue at all, every primary action a real labeled button. Picked up Task 6's
leftovers (`SearchBox.tsx`, `CategoryChips.tsx`, `icons.tsx`, the `.bg-dot-grid` globals.css rule) and
reworked only the three files the Boss scoped as homepage-exclusive (`frontend/app/page.tsx`,
`SearchBox.tsx`, `CategoryChips.tsx`) plus `globals.css` (removed the now-unused `.bg-dot-grid` rule
entirely rather than keeping a texture — "cut it if it looks busy" and this read as closer to busy than
subtle at 16px/slate-300 dots behind hero text). Left `icons.tsx` untouched: it turned out **not** to be
homepage-exclusive after all — `components/nav/PublicNav.tsx` imports `IconLightbulb`/`IconSearch` from it
— so edits there would have leaked into out-of-scope nav territory; just stopped importing the now-unused
category icons from `CategoryChips.tsx` instead of touching the shared file.

Key technique: searched for every `brand-` (the blue Tailwind token) occurrence in the three in-scope files
with a plain grep before and after editing — zero hits afterward is a cheap, reliable "no blue introduced"
check, cheaper than eyeballing a screenshot for a specific hue.

One deliberate non-fix worth remembering: `Alert`'s `kind="info"` variant (`components/ui.tsx`, shared,
out of scope) hardcodes literal `blue-50/blue-200/blue-800`, not the `brand` token. `SearchBox.tsx`'s notice
messages used to pass `kind="info"` — switched to `kind="warning"` (amber) instead of editing the shared
component, since amber reads fine semantically for "pick a file first" / "coming soon" notices and keeps
the change local to the one in-scope file.

Residual blue confirmed still present but explicitly out of scope (flagged in the report, not fixed): the
"TalentMatch" wordmark and the "Create an account" button in the global header are `text-brand-700`/
`bg-brand-600` — that's `Header.tsx`/`nav/PublicNav.tsx`, which the Boss's brief explicitly said not to
touch this round (nav gets its own pass later). Also the global `:focus-visible` outline color
(`var(--color-brand-600)`) only ever shows on keyboard focus, sitewide, by design — left alone.

Browser-automation gotcha confirmed again: a fresh full-page load of `/` genuinely has no "Sign in"/"Create
account" text in the header for roughly the first 1-2s (client-side `/auth/me` hasn't resolved yet) — don't
read a screenshot taken immediately after `goto` as "the buttons are missing," wait ~2s or check after a
scripted interaction before concluding a nav regression.

"Search by CV" mode is still a styled placeholder (shows a "coming soon" notice), not wired to a real
CV-based job-matching backend endpoint — there isn't one (`/public/jobs/{slug}/extract-cv` from Task 5 is
for the guest-apply flow on a specific job, not an anonymous homepage search-by-CV that returns a job list).
Building one would be a functional rewrite, which this round's brief explicitly excluded ("visual/copy
simplification, not a functional rewrite") — flagging this gap for the Boss rather than silently building
it or silently leaving the brief's claim ("Search-by-CV still uploads a file") unverified.

## Task 8 — AI search results UX on `/jobs` (done, verified; full writeup in
`agents/reports/dev-2026-12-07-ai-search-results-ux.md`)
The real bug wasn't the backend (Boss confirmed semantic ranking already worked) — it was
`frontend/app/jobs/page.tsx` having zero awareness of `mode=ai`: identical header/form/copy to Filters
mode, plus the backend returned `total: 30` (every seeded job, just reordered) for every AI query.

Backend fix (`backend/app/routers/public.py::search()`): the `mode=="ai"` branch now caps at
`AI_MATCH_LIMIT = 20` (top-N by cosine distance, no pagination, `total = len(rows)`) instead of returning
every published job reordered — same count-based-cap precedent as `matching.recommend_jobs` (`limit=20`),
no existing cosine-distance threshold constant anywhere in the codebase to reuse instead (checked
`shortlist.py`'s `threshold` — different metric space, scoring not embeddings).

Frontend fix: added `isAi = sp.mode === "ai" && !!sp.q?.trim()` in `jobs/page.tsx`, **deliberately mirroring
the backend's own condition** for taking the AI path (important: don't let the UI claim "AI mode" when the
backend silently fell back to a listing, e.g. `mode=ai` with empty `q`). When true: distinct "AI matches
for: '<query>'" header, single-query-box form (matches homepage `SearchBox`'s AI field) with a hidden
`mode=ai` input so resubmitting doesn't silently drop back to keyword search, "{n} AI-matched job(s)" copy
+ an explicit "Use Filters search instead" link (intentional escape hatch), no pagination links. Non-AI path
(default) is byte-for-byte the original form/copy/pagination — verified via curl diff before/after.

Verification technique worth reusing: curling the SSR HTML directly (`curl .../jobs?mode=ai&q=...`) is
enough to check header text/hidden-input/copy changes on this page — unlike Task 3's nav (which depends on
client-side `/auth/me` hydration), `/jobs` has no auth-dependent chrome, so raw SSR HTML is a trustworthy,
much cheaper check than spinning up browser-automation for a page like this.

## Task 9 — Homepage AI search goes fully inline/chat-style (done, verified; full writeup in
`agents/reports/dev-2026-12-07-inline-chat-search.md`)
Only `frontend/components/SearchBox.tsx` changed. The "AI search" tab's submit handler no longer does
`router.push("/jobs?mode=ai&...")` — it's now `async`, calls `api()` from `lib/api.ts` (the normal
browser-side fetch helper; GET-with-query-params needs nothing special, just
`` api(`/public/jobs?${qs}`) ``) directly against the already-proven `GET /public/jobs?mode=ai&q=` endpoint,
and renders a `loading|done|error` state machine right inside the search-box card: a `role="status"`
response line ("I found N jobs matching "...".") then the same `JobCard` grid `/jobs`/"Latest jobs" already
use. No backend touched — Task 8's `AI_MATCH_LIMIT=20` cap and cosine-distance ranking were already correct.

Confirmed real and repeatable via browser-automation: a real query ("data engineering job in Casablanca")
returns genuinely relevant top results with no page navigation; a nonsense query still returns 20 cards
(see below) rather than zero. One early scripted run showed 0 results for the real query only — turned out
to be the `api` container mid-restart (502s) from the same `docker compose up --build web`, not a frontend
bug; resolved itself once `api` settled to `(healthy)` and reran identically afterward. If a post-rebuild
check ever looks broken immediately after `up --build`, check `docker compose ps` for `api` still
stabilizing before trusting a single scripted pass.

Flagged, not fixed (backend-scope, needs a Boss decision): `mode=ai`'s cosine-distance search has no
relevance threshold, only the `AI_MATCH_LIMIT=20` count cap (Task 8), so it always returns its 20 nearest
neighbors even for pure gibberish — the "I couldn't find anything for ..." copy I wrote for zero results is
currently unreachable in practice as long as ≥1 job is published. A real "no good matches" UX would need a
distance-threshold decided and added to `backend/app/routers/public.py::search()`.

"Search by CV" stays the existing placeholder note (no fetch attempted) — still no anonymous CV→job-list
matching endpoint exists (confirmed again, same finding as Task 7); `extract-cv` is a single-job guest-apply
helper, not a search. The new `aiStatus`/response-line/`JobCard`-grid pattern in `SearchBox.tsx` is written
generically enough to reuse for "cv" mode once that backend endpoint exists.

## Task 10 — 2026-12-13: PII redaction gap + AI search relevance threshold (done, verified; full
writeup in `agents/reports/dev-2026-12-13-pii-and-threshold.md`)
Two small independent fixes, both now live:

1. **`backend/app/ai/guard.py::redact_pii()` was missing demographics entirely** (README claimed they
   were stripped; they weren't) — added `_DOB`/`_NATIONALITY`/`_MARITAL`/`_ID_NUMBER` regexes (FR/EN/AR),
   applied *before* `_PHONE` in `redact_pii()` so dates/ID-like digit runs don't get swallowed by the
   broader phone pattern and mislabelled. Moroccan CIN gets its own pattern
   (`[A-Za-z]{1,2}\d{5,6}`), plus generic label-based fallback. Deliberately excludes "X ans
   d'expérience" from the bare-age-redaction via negative lookahead (very common FR CV phrase for
   "years of experience", not a DOB) — worth remembering if a future false-negative report turns out
   to be this exclusion working as intended rather than a bug.
   **Real gotcha hit:** an inline `(?i)` not at position 0 of the whole pattern is a hard `re.error` on
   Python 3.11+ (not just a warning) — when concatenating alternation branches as adjacent raw-string
   literals, only put `(?i)` on the very first one, or use scoped `(?i:...)` on the others.
   Verified live post-rebuild with `docker compose exec api python -c "from app.ai.guard import
   redact_pii; ..."` (calling the exact function both LLM call sites use) on a CV with DOB/nationality/
   marital-status/CIN — none of the raw values survived.

2. **`GET /public/jobs?mode=ai` had no relevance cutoff** — always returned exactly
   `AI_MATCH_LIMIT=20` "matches" even for gibberish queries (this is the exact gap Task 9 flagged and
   left for a Boss decision). Fixed by reusing `config.py`'s existing `sem_low=0.05` (the
   cosine-*similarity* floor already used in `ai/scoring.py`'s semantic subscore to mean "not a real
   match"): pgvector's `cosine_distance` is `1 - similarity`, so filter with
   `.where(distance <= 1 - sem_low)` in the same query, before `.order_by(distance).limit(20)`. No new
   config constant needed — this is the first place in the codebase that reads `sem_low` as a
   *distance* ceiling rather than feeding it into the `(cos - sem_low) / (sem_high - sem_low)`
   normalization, so if a future change ever renames/retunes `sem_low` for the scoring formula, check
   this call site too.
   Verified live: relevant query → 20 good results; nonsense query (`"zzrqx wobble fluffy unicorn
   sandwich"`) → 0; a few moderately-relevant queries returned small non-zero/non-20 counts (2, 6, 0,
   0) confirming it's a real threshold, not a binary switch. This makes `SearchBox.tsx`'s "I couldn't
   find anything for '...'" message reachable for the first time.

**Rebuild/test infra notes for next time, since this tripped up a few things again:**
- The foreground `docker compose up -d --build api worker beat` call again exceeded the tool's ~180s
  cap and moved to background; confirmed completion via `docker images --format {{.CreatedSince}}`
  changing (not the build-log file, which stayed empty the whole time — buffered, not stalled; cross-
  checked it was genuinely still building via `tasklist | grep docker` showing live
  `docker-buildx.exe`/`com.docker.build.exe` processes before concluding that). **Rebuilding the image
  does not recreate the running containers** — still need a plain `docker compose up -d api worker
  beat` afterward (containers kept showing the *old* image's "Created 6 days ago" timestamp until that
  second command ran).
- `pip install -e '.[dev]'` inside the running container fails for the non-root `app` user:
  `Cannot update time stamp of directory 'talentmatch_backend.egg-info'` (`/srv` isn't chowned to
  `app`, only `/data` and `/srv/app/data` are, per the Dockerfile). The package is already installed
  from the image build, so just `pip install 'pytest>=8'` (bare, no `-e`) — installs to
  `~/.local`, works fine, no permission error.
- Building `TEST_DATABASE_URL` by substituting the container's own `$DATABASE_URL`: anchor the sed
  replacement to the end of the string (`s#/talentmatch$#/talentmatch_test#`), not a bare
  `s#/talentmatch#/talentmatch_test#` — the latter also matches inside `//talentmatch:<password>@...`
  (the login username appears right after the scheme's `//`), silently producing a URL for a
  nonexistent `talentmatch_test` *user* instead of the `talentmatch_test` *database*, which fails with
  a confusingly-plausible "password authentication failed" error.

## Task 11 — 2026-12-13: 6-item backlog round — hit a serious Docker build-concurrency bug, read this
  **before ever running two `docker compose build`/`up --build` calls close together again.**
  Full writeup: `agents/reports/dev-2026-12-13-backlog-cleanup.md`. Items built this round: real
  Search-by-CV backend (`POST /public/jobs/search-by-cv`, verified live), PFE/premier-emploi contract
  types (`internship_pfe`/`first_job`), `Organization.sector` backfill CLI command, optional CV upload
  at candidate registration, an anti-hallucination sentence added to `jobs_ai.py`'s system prompt, and a
  new `stale_application_nudges` Celery beat task + email template. Item 5 (stale header) was
  root-caused as already substantially fixed by the Dec-7 nav-split, not re-patched.
  **The real finding worth remembering**: starting a *second* `docker compose up -d --build <services>`
  while an *earlier* one for the same services might still be running (even for a different/overlapping
  subset) silently corrupts BuildKit's context snapshot. The resulting image gets a brand-new image ID
  and a `CreatedAt` well after your latest edits, and still **does not contain those edits** — confirmed
  by `grep`-ing actual file content inside the running container, not by `docker images --format
  {{.CreatedSince}}` (a relative string that changes every minute just from time passing — worthless as
  a "did it rebuild" signal) and not by image-ID-changed checks alone (the ID *can* change while still
  reflecting the stale/corrupted sync). The only reliable fix: let one build fully finish before
  starting another for the same services, and **always verify by grepping a distinctive string from
  your latest edit inside the actual running container** (`docker compose exec api grep -c "<marker>"
  /srv/app/<file>` — remember `MSYS_NO_PATHCONV=1` prefix in Git Bash or `/srv/...` mangles into a
  Windows path) before trusting that a rebuild shipped what you think it shipped. `docker compose build
  --no-cache <service>` run in true isolation (nothing else building concurrently) is the reliable
  recovery path once you're in this state — confirmed it actually re-downloads/re-copies everything
  fresh and (per the final monitor event right before handback) completed successfully this round.
  Separately: after a burst of container recreates, `caddy` can silently stop forwarding port 80
  (`curl`/PowerShell `Invoke-WebRequest` both get "empty reply from server" while `wget` from *inside*
  the Docker network reaches `api`/`web` fine) — `docker compose restart caddy` fixed it instantly. Check
  this before assuming the whole stack is down.
  **State at handback**: the no-cache backend rebuild finished successfully but had not yet been
  deployed (`docker compose up -d api worker beat`) or content-verified; `web` still needs its own
  isolated rebuild for item 4 (confirmed missing from the currently-served page); `backfill-sectors`
  CLI command and the stale-nudge task were never run; the full backend test suite was never run this
  round. Next session: finish that deploy+verify sequence first, *one service at a time*, before
  trusting anything else.
