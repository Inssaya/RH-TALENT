# Tester memory (durable notes, not a transcript)

Last run: 2026-12-13 round 4, QA pass on same-day backlog-cleanup (Search-by-CV, PFE/premier-emploi
contract types, sector backfill, CV-at-registration, AI-search relevance threshold, PII redaction).
Full report: `agents/reports/tester-2026-12-13-round4.md`. Round 3 doesn't appear to exist as a separate
tester report (round 2 was 2026-11-30; this session jumped straight to "round 4" per the Boss's own
framing — didn't chase down why, just followed the numbering given). Round 2 report:
`agents/reports/tester-2026-11-30-round2.md`. Round 1 report: `agents/reports/tester-2026-11-29.md`. TOTP
secrets: `agents/tester/totp-secrets.local.md` (gitignored, matches `agents/**/*.local.md` — never
duplicate these into the main report).

## Round 4 summary — what's fixed, what's new, what's still open

- Verified the dev's "infra gotcha" (concurrent `docker compose build` corrupting images, see
  `agents/reports/dev-2026-12-13-backlog-cleanup.md`) was actually resolved before trusting anything:
  grepped new code markers (`internship_pfe`, `backfill_sectors`, `stale_application_nudges`,
  `search-by-cv`, `_DOB`) inside the live containers, not just image timestamps. All present. Worth doing
  this check reflexively any time a dev report ends mid-rebuild.
- Search-by-CV, PFE/premier-emploi contract filter, CV-at-registration (both with and without a file),
  guest-apply full flow, nav split, admin Jobs/Organizations tabs: all confirmed working end-to-end via
  real browser interaction (not just curl).
- **New finding**: the AI-search relevance threshold shipped today (`sem_low`-based cosine cutoff) handles
  obvious multi-word nonsense fine but lets short garbled single tokens through as if real
  (`"asdkjhasdkjh"` → 20 results, `"xkqzwplmv"` → 8 results) — the embedding model places short/unfamiliar
  strings too close to the job-posting centroid.
- **New finding, higher priority**: that same threshold broke the homepage's own "Tech" category chip —
  `"tech jobs"` (the literal query the chip sends) → **0 results**, despite ~15+ genuinely tech jobs seeded.
  "Finance"/"HR" chips return results polluted with clearly-wrong matches (a warehouse job for "finance
  jobs"). "Marketing" chip still works well — so it's inconsistent, not uniformly broken. Chips still route
  through `mode=ai&q=...` text search unchanged (`CategoryChips.tsx`), a stopgap from before `sector` was
  populated — now that `Organization.sector` is real data, routing chips through a structural filter instead
  of AI-search semantic match would sidestep this whole class of problem.
- **New finding**: guest-apply's `/public/jobs/{slug}/extract-cv` returns empty `full_name`/`email`/`phone`
  for the 100-person CV-dataset's two-column template (confirmed via curl on 2 different dataset files),
  while a single-column fixture (`cv-lina.pdf`) extracts correctly. Almost certainly the same root cause as
  the long-known `C O N T A C T` title-extraction bug (round 2) — degraded parser doesn't handle that
  template's layout — but newly visible in today's new guest-apply confirmation step (blank fields instead
  of pre-filled). Apply still completes fine once the guest types their own info by hand; not a hard
  blocker, just a defeated UX nicety for most of the realistic test CVs.
  - **Gotcha**: `extract-cv` is rate-limited 5/hour/IP server-side — hit "Too many attempts" after ~4 calls
    in testing. Budget curl probes against this specific endpoint carefully next time.
- Sector backfill DB write confirmed real (not just code-complete): `select name, sector from organizations`
  shows all 10 seeded orgs populated correctly.
- Stale-application nudge email (dev's item 6b) not exercised this round — would need a manufactured 7+ day
  -old application and a manual Celery task trigger; still just "code shipped" as of this report.
- Mobile-viewport testing: tried again with `resize_window` (more RAM available this round per the Boss's
  note) — still doesn't work, `window.innerWidth` stays at the real desktop width regardless of resize
  target. Confirmed via `javascript_tool`, not just visually. This is a tool-level limitation, not a
  resource one — don't bother re-trying "more RAM might help" framing next time, it's not a RAM issue.

## Round 2 summary — what's fixed, what's not, what's new

- Job-detail 500, English lock, forced-2FA-lockout: all **confirmed fixed**, tested end-to-end.
- Apply flow (candidate → job detail → apply → tracking → recruiter shortlist → AI score → decision
  pipeline) **works end-to-end now** — this was blocked all of round 1, fully verified this round.
- `C O N T A C T` title bug: **still present**, root cause found — the 100-person CV dataset uses a
  two-column PDF template whose sidebar's first heading is literally "CONTACT"; the degraded (no-LLM)
  parser's title heuristic grabs the first short line of extracted text with no section-awareness, so it
  grabs that heading. Confirmed template-specific (not a general parser bug) by uploading a different CV
  (`e2e/fixtures/cv-lina.pdf`, single-column) for a brand-new candidate — title extracted correctly as
  "Data Scientist". Also found: on the recruiter's candidate-detail page, the "Experience" field for a
  CV-dataset candidate contains the CV's profile/interests/internships/projects/certifications all
  concatenated together with letter-spaced section headings preserved (`P R O F I L E`, `I N T E R N S H I
  P S`, etc.) — the degraded parser isn't segmenting sections at all for this template. Since all 100 seeded
  candidates presumably use this same template, assume the bug affects the whole dataset, not just the two
  candidates checked (`yassirbenali@example.com`, `omartazi@example.com`).
- AI assistant job-title-extraction bug (new-job-post chat puts the whole raw sentence in the Job title
  field instead of an extracted title): **still present**, re-tested with the identical round-1 message,
  identical result.
- New this round: two admin-session-expiry UX bugs (GDPR tab shows raw "Authentication required" text;
  non-admin visiting `/admin` directly hangs forever on an infinite loading spinner, no redirect/403) — both
  confirmed via Network tab 401s, neither is a security hole (backend correctly rejects), just bad frontend
  error handling. Org settings page still claims 2FA is "Mandatory for organization administrators" even
  though it's actually opt-in now (recruiter logged in with zero TOTP prompt) — stale copy, Medium.
- Stale/wrong-user header during login transitions reproduces much more broadly than round 1 realized — not
  just deep links, also plain `/login` navigation while another account is authenticated, and right after
  submitting a new login. Cosmetic only (no cross-account data leak), but worth a proper fix eventually.
- Positive new-this-round: "For you" recommendations are now fully functional (real % match + explanations,
  not round 1's placeholder); hidden-text-in-CV prompt-injection defense works and is surfaced consistently
  across candidate detail / shortlist / Admin AI-supervision (`hidden_text` flag counter).

## Test accounts I created / activated

- Candidate (no 2FA): `tester.candidate.20261129@example.org` / `TesterPass2026!` — email not verified
  (didn't click "send the link again", SMTP_HOST is empty in .env so it would no-op anyway).
- Enabled TOTP 2FA on `recruteur1@demo.example.org` (org "Atlas Logistique"), `recruteur2@demo.example.org`
  (org "Nova Data"), and `admin@example.com`. Secrets + otpauth URLs in totp-secrets.local.md. Get a fresh code
  any time with:
  `docker compose exec api python -c "import pyotp; print(pyotp.TOTP('<secret>').now())"`

## Big-picture thing to check FIRST on next run

Before trusting anything about what's "live": check whether `docker compose build web` succeeds. Last time
(2026-11-30) it failed on a TypeScript error in `frontend/components/Providers.tsx` (`l === "ar"` after
`l !== "en"` narrows `l` to `"en"`), which meant the running `web` container was stale and none of that
session's in-progress frontend fixes (English-only lock, Dockerfile healthcheck fix) were actually deployed —
the site was still serving French with fr/ar fully enabled. If that's been fixed and redeployed, re-verify the
English lock end-to-end (no manual locale-switch workaround needed) and re-check the Dockerfile HEALTHCHECK
(`docker inspect <web-container> --format '{{json .State.Health}}'` — was `unhealthy` with
"connection refused" against 127.0.0.1:3000 on the stale image).

## Known-bad until fixed (don't re-waste time re-discovering)

- `/jobs/[slug]` (job detail page) 500s for every seeded job because `draft.missions` is always `null` from
  `seed-demo` and `frontend/app/jobs/[slug]/page.tsx` does `d.missions.length > 0` with no null guard (line
  ~73). Blocks the entire apply/tracking flow. Check if fixed before re-testing apply flow.

## Useful technique notes

- Two Chrome browsers are connected to this account; `tabs_create_mcp` / `navigate` will refuse to proceed
  until you call `list_connected_browsers` then `select_browser`. Last time "Browser 1" turned out to be a
  decoy/unreachable for this machine's localhost (navigation silently failed, screenshot errored "Frame
  showing error page"); "Browser 2" worked. Try Browser 2 first next time, but verify with a screenshot before
  assuming either one is right.
- `resize_window` did NOT change the actual viewport in this environment (reported viewport stayed 1485x631
  after resizing to 380x800) — this is a real desktop Chrome window, not a true responsive/headless viewport.
  Mobile-layout testing needs a different approach next time (maybe DevTools device emulation via computer
  tool, or just trust the old audit's a11y notes on touch targets). Round 2 update: confirmed again
  (`window.innerWidth` still 1485 after a 390x844 resize, checked directly via `javascript_tool`), and tried
  injecting a 390x844 `<iframe>` pointed at the site as a workaround — the iframe failed to load (looks
  frame-ancestors/X-Frame-Options blocked). Still no working approach for true mobile-viewport testing with
  this tool set as of round 2.
- The admin session (and probably others) seems to expire well within a single testing session (noticed
  after maybe 20-30 min of other work: client-side tab switches on `/admin` started getting 401s while the
  already-rendered page still looked logged in). If a round takes a while, don't assume a login from early
  in the session is still good later — re-check or just re-login before trusting admin-area results.
- Two CV-dataset candidates in a row (`yassirbenali@example.com`, `omartazi@example.com`) both had "Let
  recruiters find my profile" **unchecked** by default — so `Suggested talents` on a job showing "No
  matching profile for now" is expected/by-design for this dataset, not a bug, unless you find a profile
  that is marked discoverable.
- To find which `recruteurN@demo.example.org` maps to which seeded org: no CLI/admin shortcut found for
  this; just trial-login guessing worked (recruteur10 = "Horizon Retail", first org alphabetically in the
  admin Organizations list) — admin Organizations tab lists org names but not which recruiter owns them.
- `python -m json.tool` on Windows git-bash can visually mangle UTF-8 (showed `Ã©` for "é") purely as
  a terminal/locale artifact — always double check with `json.load` + `repr()` in Python before reporting an
  encoding bug; the actual API responses were correctly UTF-8 encoded both times I double-checked.
- IDOR / cross-org testing pattern that worked well: log into a second demo recruiter account (each
  `recruteurN@demo.example.org` is its own org), grab a job/application UUID from its dashboard, log back into
  the first account, hit that UUID's URL directly. Both recruiter-jobs and recruiter-applications routes
  correctly returned "Not found" — authorization is enforced server-side (positive finding, not a bug).
