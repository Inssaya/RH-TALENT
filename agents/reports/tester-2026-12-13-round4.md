# Tester report — round 4 — 2026-12-13

Scope: QA pass on today's backlog-cleanup items (`agents/reports/dev-2026-12-13-pii-and-threshold.md`,
`agents/reports/dev-2026-12-13-backlog-cleanup.md`) via real browser-driven testing, plus a general
regression check. The user is separately doing hands-on work on an external-job-listings feature with the
Boss — not built yet, out of scope here, not touched.

**Pre-check**: verified the dev's own "infra gotcha" (concurrent `docker compose build` corrupting images)
is resolved — grepped inside the live `api`/`web` containers for `internship_pfe`, `backfill_sectors`,
`stale_application_nudges`, `search-by-cv`, `_DOB`/`NATIONALITY` (guard.py), and the register-page CV field;
all present. `organizations.sector` confirmed populated in the DB for all 10 seeded demo orgs (backfill
actually ran, not just code-complete). Containers `api`/`web` were "Up 9 minutes" at session start,
consistent with a genuine recent clean rebuild.

## Confirmed working

- **AI search, real queries**: "data engineering job in Casablanca" → 12 relevant results (Ingénieur
  Data/Data Engineer jobs). Multi-word nonsense ("zzrqx wobble fluffy unicorn sandwich banana") → 0 results,
  "I couldn't find anything for '...'. Try different words." renders correctly (not just theoretically
  reachable — visually confirmed, no console errors).
- **Search by CV**: uploaded a real CV from the seed dataset (`ai-cv__anas-lahlou...pdf`) via the homepage
  "Search by CV" tab → "I found 15 jobs matching your CV", top results genuinely relevant (Data Scientist ×2).
  Uploading a gibberish text file → "I couldn't find a good match for your CV. Try AI search or Filters
  instead." (its own distinct, well-worded empty state, not a generic error). Uploading a PNG image → clean
  red error box "Something went wrong while reading your CV. Please try again." — no crash, no raw
  stack/console error, graceful failure as required.
- **PFE / premier-emploi contract types**: `/jobs` filter dropdown shows "PFE internship" and "First job"
  alongside the existing options. Filtering by either (`?contract=internship_pfe`, `?contract=first_job`)
  returns a clean "0 job(s)" with no error, as expected since no seeded job uses them yet.
- **CV upload at registration — with CV**: registered a new candidate with a CV attached
  (`ai-cv__hajar-fassi...pdf`) → redirected straight to `/candidate`, profile auto-populated ("This profile
  was extracted automatically from your CV", Title: "Machine Learning Engineer (Vision)", Experience: 2.1
  years, Languages listed), and "For you" recommendations immediately populated with relevant % matches
  (Data Scientist 71%, etc.). Full pipeline confirmed end-to-end, not just "didn't crash."
- **CV upload at registration — without CV**: registered a second candidate with no file → clean empty
  state ("Upload my CV to build my profile", "Upload your CV to get recommendations."), no errors, account
  creation unaffected either way.
- **Guest apply flow, full run**: uploaded a CV on a job detail page as a guest → confirmation step shown
  ("Is this you? You can correct anything before sending...") → filled the (blank — see finding below) name/
  email fields → submitted → "Application received. A confirmation e-mail with your tracking link is on its
  way." → "Track my application" → tracking page loads correctly with status "Under review" and the
  withdraw/erase/download-data self-service links. No console errors at any step.
- **Nav split regression check**: public nav shows only "Signed in as X · Go to your dashboard" for any
  logged-in role when on a public page (verified for a recruiter, a brand-new candidate, and Platform Admin,
  all three landing on `/`, `/login`, `/register`). Recruiter nav ("My job posts", "Organization") and Admin
  nav ("Administration" + Overview/Organizations/Jobs/GDPR requests/Audit log/AI supervision tabs) render
  correctly and distinctly for their respective roles — no leakage of the wrong role's nav items observed.
- **Admin area — Jobs & Organizations tabs** (round 2 flagged as under-explored): both load cleanly, no
  console errors. Organizations tab lists all 13 orgs (10 seeded + 3 leftover test orgs from earlier rounds)
  with Verify/Suspend controls; Jobs tab lists all 30 published jobs with Suspend controls. Functioned
  correctly for a fresh admin login (2FA/TOTP still required for this account as set up in round 2, worked
  fine).
- **Job detail pages**: loaded correctly for multiple jobs across multiple orgs, no 500s (the round-1
  `missions`-null crash stays fixed).
- Sector backfill itself (the DB write) is real: `select name, sector from organizations` shows all 10
  seeded orgs with correct non-empty values (logistics/tech/healthcare/manufacturing/finance/consulting/
  automotive/retail — matches the dev's mapping).

## New findings, with severity

1. **(Medium) AI search relevance threshold is unreliable for short/generic queries, not just for
   obvious nonsense sentences.** The new `sem_low`-based cutoff correctly rejects long nonsense phrases
   ("zzrqx wobble fluffy unicorn sandwich banana" → 0), but single garbled tokens slip through as if they
   were real: `"asdkjhasdkjh"` → 20 results, `"xkqzwplmv"` → 8 results, both rendered as normal job-card
   grids with no indication anything is off. The embedding model is apparently placing short/unfamiliar
   tokens close enough to the "centroid" of job postings to clear the 0.95-distance bar. This directly
   undermines the stated goal ("a nonsense query returns few/no results and doesn't ... look broken") for an
   entire class of input a real user would plausibly type (a typo-heavy or truncated search).

2. **(Medium, same root cause as #1) The homepage's own "Tech" category chip returns 0 results post-fix**,
   while "Finance"/"HR" return results polluted with irrelevant jobs. Chip → query mapping is unchanged
   (`frontend/components/CategoryChips.tsx` still submits `mode=ai&q="tech jobs"` etc. — confirmed in code,
   this is pre-existing and explicitly out of scope per its own comment, not something dev touched today).
   But the *new* threshold interacts badly with it: `"tech jobs"` → **0 AI-matched jobs** even though ~15+
   of the 30 seeded jobs are genuinely tech roles (Data Scientist, Ingénieur Data, Développeur Front/Back-end,
   etc.) — this is the platform's flagship category returning nothing on a one-click homepage action.
   `"finance jobs"` → 1 result, and that result ("Cariste magasinier" / warehouse operator at Médina Santé)
   isn't a finance job at all. `"HR jobs"` → 3 results, 2 legitimately HR ("Chargé de recrutement") + 1
   "Accountant" (not HR). `"marketing jobs"` → 4 results, all genuinely marketing/sales — this one works
   well, showing the problem is inconsistent rather than universal. Recommend: either tune `sem_low` with a
   broader validation query set (not just the 4-5 spot-checks in the dev report), or stop routing the
   category chips through AI-search semantic matching now that `Organization.sector` is actually populated
   and could filter structurally instead (the chips' own code comment says this routing was only a stopgap
   "`Organization.sector` doesn't exist as a populated field yet" — that's no longer true).

3. **(Medium) Guest-apply CV contact-info extraction (`/public/jobs/{slug}/extract-cv`) returns completely
   empty `full_name`/`email`/`phone` for the 100-person CV-dataset's two-column template**, leaving the new
   "Is this you?" confirmation step with blank fields for the guest to fill in by hand — which works
   functionally (guest can still type their info and apply successfully, confirmed end-to-end) but defeats
   the UX purpose of the auto-fill confirmation step for what is presumably the majority of realistic test
   CVs. Verified via direct `curl` against the live endpoint:
   - `cv-lina.pdf` (single-column e2e fixture) → `{"full_name":"Lina Benali","email":"lina.benali@...",
     "phone":"+212 6 12 34 56 78"}` — correct.
   - `ai-agri__abdelilah-kadiri...pdf` and `ai-cv__hajar-fassi...pdf` (both from the 100-CV dataset) →
     `{"full_name":"","email":"","phone":""}` for both, despite the files visibly containing a name/email
     (encoded in their own filenames) and despite the *same* underlying `extract_profile()` call
     successfully pulling a rich profile (title, experience, languages) from the identical file when used
     via candidate registration.
   - This is almost certainly the **same known degraded-parser/two-column-template gap** tester memory
     already flagged in round 2 (`C O N T A C T` title bug, concatenated un-segmented sections) — not a new
     regression from today's work, but newly user-visible in the brand-new guest-apply confirmation flow,
     and worth re-surfacing since it affects a feature shipped today. Since the dataset is ~100 CVs and all
     apparently share this template, this likely affects guest-apply confirmation broadly, not just the two
     files tested.
   - **Caveat**: `extract-cv` is rate-limited 5/hour/IP server-side (`backend/app/routers/public.py:167`,
     confirmed by hitting "Too many attempts, please retry later" after ~4 calls) — stopped further probing
     of this specific endpoint to avoid exhausting the window; could not test a wider sample this round.

4. **(Low/cosmetic) `get_page_text` tool quirk, not an app bug**: after a "Search by CV" submission,
   `get_page_text` briefly returned a bare `…` where the results should be, even once the network request
   had actually completed (confirmed via screenshot showing real results already rendered). Noting this only
   so a future round doesn't mistake a `get_page_text` scoping/timing artifact for a frontend loading-state
   bug — screenshots were consistently more reliable than `get_page_text` for this page's SPA-style updates.

## Positive notes carried over from prior rounds, re-confirmed

- Job-detail 500, English lock, 2FA opt-in, apply-flow end-to-end, IDOR protections: all still fine
  (spot-checked, not exhaustively re-run).
- "For you" recommendations continue to work well for both existing and brand-new candidate accounts.

## Console errors

No console errors or exceptions observed on any page tested (homepage all search modes, `/jobs` with
filters, job detail pages, candidate registration both paths, guest apply through tracking, recruiter
dashboard, admin Overview/Organizations/Jobs). Checked explicitly with `read_console_messages` after each
major flow, not just visually.

## Couldn't test / out of scope this round

- **PII redaction**: per the Boss's brief, server-side-only, not browser-visible — skipped, Boss's own
  direct code/CLI verification stands as-is.
- **Mobile viewport**: `resize_window` to 390×844 still does not change the actual rendered viewport
  (`window.innerWidth` stayed 1336 after resize, verified via `javascript_tool`) — same tool limitation
  noted in round 2, not resolved by more available RAM (this is a tool-level limitation, not a
  resource-contention one). Still no working method for true mobile-viewport testing with the current tool
  set.
- **Stale-application nudge email (item 6b)**: not exercised — would require manufacturing a 7+ day-old
  non-final application and manually triggering the Celery task; out of time budget this round given the
  number of other items. Flagging as still "code shipped, not yet verified live" per the dev's own report.
- GDPR requests / Audit log / AI supervision admin tabs: not clicked into this round (Jobs/Organizations
  were the specifically-flagged ones); Overview counts (118 users, 187 applications, 186 scored, 0 failed)
  look internally consistent, no red flags from the dashboard numbers alone.
- French/Arabic and company-onboarding: untouched, per standing instructions.

## Test accounts created this round

- `tester.round4.withcv.20261213@example.org` / `TesterPass2026Round4!` — candidate, registered with CV,
  profile auto-populated.
- `tester.round4.nocv.20261213@example.org` / `TesterPass2026Round4!` — candidate, registered without CV.
- One guest application submitted on "Nurse · Horizon Retail" under
  `abdelilahkadiri.guest.test@example.org` (test data only, tracking link captured in session but not
  reused/saved anywhere durable since it's trivially reproducible).

## Recommendation

Most worth fixing next: **#2 (category chips / AI-search threshold interaction)** — it's the most visible,
since it breaks a one-click action on the homepage itself ("Tech" → nothing), not an edge case a user has to
go looking for. #1 and #3 are real but lower-visibility (require an unlucky exact query or affect only the
confirmation-step UX, not the ability to apply). Given category chips, "tech jobs" literally returning zero
results on a recruiting platform's primary landing page is the one I'd fix before anything else this round.
