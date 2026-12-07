# TalentMatch — Tester report, round 2

Dated 2026-11-30. Browser-driven re-verification after this session's fixes: job-detail 500 fix, English-only
lock, opt-in 2FA, and the 100-candidate CV dataset. Prior reports: `agents/reports/tester-2026-11-29.md`
(round 1), `agents/tester/memory.md`, session context in `agents/reports/session-context.md`.

## Headline

The three blockers from round 1 are genuinely fixed and verified end-to-end: job detail pages render, the
English-only lock holds across every page visited (no French UI chrome, no fr/ar in the language selector),
and no role was forced into 2FA setup. The **full apply flow works end-to-end for the first time**: CV-dataset
candidate → job detail → one-click apply → tracking in "My applications" → recruiter shortlist → real AI
score → candidate decision pipeline (Interview/Hire/Reject). The known `"C O N T A C T"` title bug is
**still present**, and this round found its root cause and a wider blast radius than previously reported.
Also found: two new session/authorization UX bugs in the admin area, and a stale-header auth bug that
reproduces reliably on every account switch, not just deep links.

## Re-verified from round 1

| # | Round-1 finding | Status this round |
|---|---|---|
| Job detail page 500s for every job | **Fixed.** Opened multiple job detail pages (guest, candidate, recruiter) — all render correctly with full job content and a working Apply panel. |
| Stale `web` build / English lock not active | **Fixed.** `/jobs`, `/login`, `/candidate`, `/recruiter`, `/admin` all show English UI chrome only; language `<select>` shows only "English" (fr/ar not present/selectable). Job *content* (titles, descriptions) is still French for many seeded jobs — that's seed data, not a locale-lock issue, and out of scope per instructions. |
| 2FA forced lockout for org admins/recruiters | **Fixed.** Logged into a fresh demo recruiter (`recruteur10@demo.example.org`, org "Horizon Retail") directly with email+password, no TOTP prompt at all. Candidate registration also has no 2FA step. `admin@example.com` (which had 2FA enabled since round 1) still correctly prompts for TOTP — opt-in persists per-account as expected. |
| AI assistant job-title extraction bug ("New job post" chat) | **Still present, unchanged.** Re-sent the exact round-1 test message ("We need a Junior QA Engineer in Casablanca, permanent contract, skills: manual testing, Selenium, SQL."). Location (Casablanca, Maroc) and contract (permanent) parsed correctly; **Job title field was set to the entire raw sentence** again, not "Junior QA Engineer". Skills parsed as "Software testing, SQL" — Selenium still dropped. Left as an unsaved draft, not published. |
| `C O N T A C T` CV title-extraction bug | **Still present — see new findings below for root cause and scope.** |
| Delayed-rejection/cancel-window, tamper-evident audit log, cross-org IDOR protection | Not re-tested in depth this round (time budget went to the previously-blocked apply flow and new areas); no reason to believe these regressed. |

## New findings this round, with severity

### High — CV profile extraction doesn't just mis-title, it jumbles whole sections (root cause found)
Opening a CV-dataset candidate's "My profile" (tested on two accounts, `yassirbenali@example.com` and
`omartazi@example.com`) shows **Title = "C O N T A C T", City = empty, Summary = empty** on both, despite
Skills, Experience-years and Languages extracting fine. On the recruiter-side candidate detail page, the
"Extracted profile → Experience" field for Yassir Benali contains the CV's profile summary, interests,
internships, key projects and certifications all concatenated into one blob, with several original section
headings preserved as letter-spaced text (`P R O F I L E`, `I N T E R N S H I P S`, `K E Y P R O J E C T S`,
`C E R T I F I C A T I O N S`) — i.e. the degraded (no-LLM) parser isn't segmenting the CV into sections at
all for this template, it's just extracting running text and bucketing most of it under "Experience".

**Root cause, confirmed by extracting the raw PDF text directly**: the seeded CV-dataset PDFs use a
two-column template whose left sidebar starts with the literal heading `CONTACT` (name/city/phone/email),
followed by `TECHNICAL SKILLS`, then `EDUCATION`. The degraded parser's title heuristic is almost certainly
"first short line of extracted text", which for this template is the sidebar's section header, not the
person's job title. This explains why it's identically "C O N T A C T" across every CV-dataset candidate
checked — **it's template-specific to the 100-person seed dataset, not a general CV-parser failure.**
Confirmed this by uploading a different, non-dataset CV (`e2e/fixtures/cv-lina.pdf`, single-column format)
for a brand-new candidate: Title extracted correctly as **"Data Scientist"**, Summary extracted correctly in
French, City was the only empty field. So the parser works fine on a normal CV shape; it specifically breaks
on the two-column sidebar template used for the 100-candidate dataset — which, given 100 real accounts use
exactly that template, means **the bug affects the entire CV dataset**, not an edge case.

Practical impact: recruiters see "C O N T A C T · 6 yrs" as the candidate's headline on every shortlist row
and pipeline card (confirmed on the Ingénieur Data job's shortlist/pipeline for Horizon Retail), which looks
unprofessional and makes shortlists harder to scan at a glance.

### Medium — Admin session expiry shows a raw error or hangs forever instead of redirecting to login
Discovered by accident while the admin session's access token expired mid-testing:
- Switching to the "GDPR requests" tab inside `/admin` (a client-side tab, no full navigation) showed the
  text **"Authentication required"** in place of the tab content, while the rest of the page (header, other
  tabs' already-rendered data) still looked logged-in. Network tab confirmed `GET /api/admin/stats` and
  `GET /api/admin/requests` both returned `401`. A full page reload of `/admin` correctly redirected to
  `/login?next=%2Fadmin`, so the backend-side expiry is fine — only the in-page client-side fetch fails
  silently/ungracefully.
- Separately, navigating straight to `/admin` while authenticated as a **non-admin role** (observed via a
  pre-existing recruiter session already logged into this browser profile, not an account created this
  session) does not redirect or show a 403 at all: the page hangs on an infinite `…` loading spinner forever,
  while the header still shows that user's name and a stale recruiter-only nav ("My job posts",
  "Organization"). Confirmed via network tab: `GET /api/admin/stats` and `GET /api/admin/requests` both
  returned `401` and the page never recovers from that state.

Neither case is a security hole (the backend correctly rejects unauthorized/expired requests both times),
but both are dead-end UX: a user has no way to know what happened or how to get back to a working page
short of manually editing the URL.

### Medium — Org settings 2FA copy contradicts actual (opt-in) behavior
`/recruiter/org` → "Two-factor authentication" section still reads **"Mandatory for organization
administrators."**, followed by a "Set up two-factor authentication" button. This is stale copy: the same
account (`recruteur10@demo.example.org`, org admin of "Horizon Retail") logged in directly with no TOTP
prompt at all, confirming 2FA is in fact optional for this role now, as intended by this session's fix. The
UI text was not updated to match, which could either worry an admin into thinking they're forced to set it
up, or — worse — give a false sense of enforced security to anyone relying on that claim.

### Low — Stale/wrong-user header during login and account-switch transitions (reproduced more broadly than round 1)
Round 1 only saw this on deep-linked recruiter pages. This round it reproduced on **every** login transition
tried: navigating to `/login` while a different account was still authenticated kept showing the old
account's name and nav links in the header for the full duration of the sign-in form (including through a
2FA prompt), only swapping over once the new session actually resolved. Also reproduced the reverse way:
right after submitting a new candidate login, the header briefly showed the *previous* account's name and a
recruiter-style nav before settling on the new candidate's own header. Purely cosmetic (no data leaked
across accounts — confirmed each account's own data loaded correctly once settled) but confusing, and more
pervasive than round 1 suggested.

### Low — Analytics "Median time to score: 0 s"
Job Analytics tab (e.g. Ingénieur Data / Horizon Retail, 7 real applications) shows "Median time to score:
0 s". Plausible given rule-based scoring is near-instant, but worth confirming this metric is actually
measuring something (vs. a stat that's never populated) once real timing data would be meaningful, e.g. once
LLM-based scoring is enabled.

## Positive findings worth flagging

- **Apply flow works end-to-end, for the first time this project could verify it**: CV-dataset candidate
  logs in → job detail page shows a pre-filled "Apply in one click" panel → submits → "Application received"
  confirmation → appears correctly in "My applications" as "Under review" → recruiter's shortlist shows the
  same application with a real rule-based AI score (50/100, with full breakdown: skills/location/similarity/
  education/languages/experience/requirements, "what would raise the score", evidence quotes from the CV) →
  decision buttons (Interview/To contact/Reject/Pin) correctly move the application through a Kanban-style
  pipeline (tested "Interview", which correctly unlocked "Hire"/"Offer made" as next steps).
- **CV upload for a brand-new (non-dataset) candidate works well**: registered a fresh account, uploaded a
  different-template CV, got "CV analysed" with correctly extracted Title ("Data Scientist"), Summary (in
  French, matching the CV's language), Skills, years of experience and languages. Also exercised the
  fallback "apply with another CV" form (the guest-apply panel) as this new, email-unverified candidate —
  works correctly even though "Apply in one click" is appropriately disabled until email is confirmed.
- **"For you" job recommendations are now a real, working feature** (round 1 called this a non-functional
  placeholder with zero jobs). With 100+ candidates and 30 jobs of real data, a fresh candidate immediately
  gets a ranked list of 20 jobs with percentage match scores and a "Why this job: <matched skills>"
  explanation line, and the applied job correctly gets an "Applied" badge once submitted.
- **Hidden-text-in-CV detection is working and surfaced consistently across the product**: Yassir Benali's
  CV apparently contains hidden/invisible text; the system flagged "⚠ Hidden text removed" on the shortlist
  row, the candidate detail page ("Hidden text removed · Assessed by rules (no LLM)"), and in Admin → AI
  supervision as a counted flag type (`hidden_text: 1`), along with "Hidden text was found in the file and
  ignored: «Engineering Degree, Data Engineering»" shown verbatim to the recruiter. This looks like a
  deliberate prompt-injection/keyword-stuffing defense in the CV pipeline and it is working correctly and
  transparently — worth protecting in any future refactor.
- **Admin → AI supervision gives good visibility with real volume behind it**: 100% rule-based rate (no LLM
  configured, consistent with `/how-ai-works` copy), per-call-type counts (`cv_extract`: 281, `requirement_assess`:
  181, `job_chat`: a couple), 0 errors across all call types, and flag counters for `hidden_text` and
  `skills_without_context` that match what's visible on individual candidate pages.
- **Job Analytics tab is solid with real data**: score distribution histogram, "required skills most often
  missing" with percentages (useful "consider making it nice-to-have" nudge), status breakdown, CV
  language/reading-method breakdown — all populated correctly for a job with 7 real applications.
- Recruiter decision pipeline (Shortlist → Pipeline Kanban view) correctly reflects decisions in real time;
  Settings tab (job quality score, score weights, eliminatory criteria, anonymous screening) all rendered
  with real data and didn't error.

## Console errors

- None observed during the apply flow, candidate registration/CV upload, recruiter shortlist/pipeline/
  analytics/settings, or admin overview/AI-supervision. `read_console_messages` returned "no errors" at every
  checkpoint tested.
- No client-side console errors accompanied the two admin-session-expiry bugs above either — both failures
  are silent from a console perspective; only the Network tab shows the `401`s. Worth noting for whoever
  fixes it: there's nothing in the console to grep for, it has to be reproduced by letting/forcing a session
  to expire.

## Couldn't test

- **Mobile layout.** Tried `resize_window` to 390×844 again as round 1 did (same non-result: tool reports
  success but `window.innerWidth` stayed 1485 afterward, confirmed via direct JS). Tried a workaround this
  round — injecting a 390×844 `<iframe>` pointed at the site into the live page to get a genuine narrow
  layout viewport — but the iframe failed to load (looked blocked, consistent with a frame-ancestors/
  X-Frame-Options policy). No further workaround available with the current tool set; still unverified.
- Did not re-exercise the delayed-rejection/cancel-window flow or cross-org IDOR checks this round (both
  confirmed working in round 1); no indication they regressed, just not re-tested to leave time for
  previously-blocked areas.
- Did not test the recruiter "Invite" member flow or email-based flows generally (`SMTP_HOST` is empty, so
  no real mail transport exists locally) — consistent with round 1.
- Did not check Admin → Organizations verify/suspend actions or Admin → Jobs tab in depth this round (only
  glanced at Organizations to find the Horizon Retail recruiter account); worth a look next round.
- Left the "Junior QA Engineer" AI-assistant draft job unsaved/unpublished, as round 1 did, to avoid
  polluting Horizon Retail's real job list.

## Test accounts used/created this round

- CV-dataset candidates logged into (no accounts created, used existing seeded accounts): `yassirbenali@example.com`,
  `omartazi@example.com` (password for both: see `agents/dev/credentials.secret.md`).
- Recruiter: `recruteur10@demo.example.org` (org "Horizon Retail") — identified by trial login, no 2FA ever
  set up on this account (consistent with the opt-in fix). Advanced one real application (Yassir Benali →
  Ingénieur Data) to "Interview" status; left it there rather than reverting, since it's test data.
- Admin: `admin@example.com`, 2FA via existing secret in `agents/tester/totp-secrets.local.md`.
- New candidate created this round: `tester.newcandidate.20261130@example.org` / `TesterPass2026Round2!` —
  email not verified (no SMTP locally); uploaded `e2e/fixtures/cv-lina.pdf` as its CV; applied to "Data
  Scientist · Rif Finance" via the guest-style apply form (one-click apply is correctly gated on email
  verification, which can't complete in this environment).
