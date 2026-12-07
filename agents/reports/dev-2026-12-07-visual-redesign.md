# Dev report — 2026-12-07 — Homepage hero/search visual redesign (Jobzyn-inspired)

## Task
Pure visual/CSS redesign of the homepage hero + `SearchBox` to match the structure and visual language
of a reference screenshot (Jobzyn) the Boss examined directly and relayed precisely: dotted background,
centered layout, dark bold multi-line headline with one accented word, centered gray subtitle, a white
bordered search card with mode tabs *inside* the card (not floating above it), a circular arrow submit
button, and a row of icon+label category chips below the box. English-only and no company-logo markup
were both respected (neither touched). No backend changes.

## Files changed
- `frontend/components/icons.tsx` (new) — hand-rolled inline SVG icons, stroke-based, 16-20px, no new
  dependency (matches this project's established convention, e.g. the inline sparkline used for candidate
  KPIs): `IconSearch`, `IconUpload`, `IconSliders`, `IconArrowRight`, `IconCode`, `IconChartBar`,
  `IconPeople`, `IconMegaphone`, `IconTrendingUp`, `IconWrench`, `IconBriefcase`, `IconBuilding`,
  `IconLightbulb`.
- `frontend/components/SearchBox.tsx` (rewritten) — same state/logic as before (3 modes, same
  placeholders/hints, same submit behavior per mode — AI search and Filters `router.push` to `/jobs`,
  CV mode still shows the "coming soon" note, untouched), restyled only: white `rounded-xl` card with a
  `border-2 border-brand-100` border, the 3 mode tabs now render as a row *inside* the top of the card
  (icon + label each, active tab gets a `border-brand-600`/`text-brand-700` underline) instead of a
  separate pill control floating above a dark glass panel, and the submit button is now a circular
  `h-10 w-10 rounded-full bg-brand-600` icon button (`IconArrowRight`) instead of a rectangular
  "Search with AI" button.
- `frontend/components/CategoryChips.tsx` (new) — row of 8 wrapped pill buttons (Tech, Finance, HR,
  Marketing, Sales, Engineering, Consulting, Real Estate), each with an icon. See "Category chips" below
  for the backend-constraint decision.
- `frontend/app/page.tsx` — hero section: replaced the `bg-gradient-to-br from-brand-700 to-brand-500`
  dark panel with `bg-dot-grid` (new CSS class), centered the content (`text-center`), restyled the
  headline to large/bold/dark (`text-ink`) with "AI" wrapped in `<span className="text-brand-600">`,
  recentered the subtitle in gray, and added `<CategoryChips />` below the search box. Nothing else in
  the page changed — the 3 value-prop cards and "Latest jobs" grid are untouched.
- `frontend/app/globals.css` — added a plain `.bg-dot-grid` CSS class (radial-gradient dot pattern,
  16px grid, slate-50 base to match the body background), no image asset.
- `frontend/components/nav/PublicNav.tsx` — added small icons (`IconSearch`, `IconLightbulb`) next to
  "Jobs" and "How the AI works", for visual consistency with the reference's nav icons, per the task's
  "secondary, use your judgment" note. Nothing else about the nav changed (role separation into
  Public/Candidate/Recruiter/Admin navs already existed from a previous round and wasn't touched).

## Headline accent word choice
Restructured "Our AI finds you the best matching jobs." into three `t()` calls so the middle word "AI"
gets its own `<span>`: *"Our **AI** finds you the best matching jobs."* Chose "AI" over "matching"
because it's the shorter, more central word and reads naturally as the one emphasized term — matches the
task's own example. Confirmed splitting the string into fragments doesn't break i18n: `translate()`
returns the key unchanged for `locale === "en"` (always true right now, fr/ar are locked), and for fr/ar it
falls back to the key too when a fragment isn't in the dictionary — so this is a safe, lossless split, not
a translation regression. Existing fr/ar dict entries for the old full sentence were left untouched (not
deleted, matches the policy of not touching fr/ar).

## Category chips — backend-constraint decision
Per the task's explicit call-it-yourself constraint (`Organization.sector` is empty for all seeded demo
orgs), went with option (a): each chip submits a plain-text query through the existing AI-search mode,
e.g. clicking "Tech" navigates to `/jobs?mode=ai&q=tech+jobs`. Verified `/jobs/page.tsx` forwards every
incoming search param (including `mode`) straight to `GET /public/jobs`, and that endpoint already handles
`mode=ai&q=...` via the real pgvector semantic-search path built in the previous round (not a no-op) — so
chips return genuinely relevant results today, not a dead end. Chips are not inert.

## Verification (browser-automation skill, not just a successful build)
Ran `docker compose up -d --build web` — rebuilt cleanly, no TypeScript errors, `web-1` came up healthy.
Then loaded `http://localhost/` headless and inspected the actual rendered page:
- Zero console errors/warnings and zero failed requests on initial load; a background `401` on
  `/api/auth/me` (expected for an anonymous visitor, pre-existing, unrelated) and one `404` (pre-existing,
  present identically before and after this change — not something this task introduced, did not
  investigate further since it's out of scope for a pure CSS task).
- Full-page screenshot confirmed, side by side against the brief: visible dotted background behind the
  whole hero, centered content, large bold dark headline with "AI" in brand blue, centered gray subtitle,
  white rounded-xl card with a visible brand-colored border, 3 tabs (with icons) as a row at the top of the
  card with "AI search" active by default, text input with a circular blue arrow button at the end, and a
  wrapped row of 8 icon+label pill chips below the box, all centered and not edge-to-edge.
- Scripted clicks on "Search by CV" and "Filters" tabs: both switch correctly — hint text, input layout
  (file picker vs. two text inputs + city), and the circular submit button all update per mode, with the
  active tab's underline/color moving to the clicked tab. Screenshots of both states look correct, no
  overflow or clipping.
- No company-logo markup was added anywhere (confirmed by inspection of every changed file).

One pre-existing, unrelated observation noticed while screenshotting: the homepage's "Latest jobs" section
showed "No job is published yet." — this is a backend/data-state question (e.g. published-job filtering or
local seed state), not a frontend/visual issue and not something this task touched or investigated further;
flagging in case it's unexpected to the Boss.

## Not done / explicitly out of scope (per task instructions)
- No backend changes of any kind.
- No changes to AI-search/search-by-CV/guest-apply *logic* — only `SearchBox`'s presentation.
- No French/Arabic changes.
- No company-logo markup anywhere.
- Did not touch Candidate/Recruiter/Admin nav styling beyond what already existed — only PublicNav got the
  icon treatment, since that's the nav visible on the hero's own page.
