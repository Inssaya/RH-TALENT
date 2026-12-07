# Senior Engineer report — minimal homepage redesign (course correction)

Date: 2026-12-07

## Context
A previous agent was mid-way through matching a busier, icon-heavy, orange-accented reference-site style
(Task 6, see `agents/reports/dev-2026-12-07-visual-redesign.md`) when the user corrected course with new,
more specific, and higher-priority rules: minimal words, minimal design, minimal colors, **no blue at all**,
more clearly-labeled action buttons, minimal steps, no clutter. This round reworks what that agent left on
disk to match the new rules, strictly scoped to the public homepage only.

## Scope respected
Per the brief, only touched: `frontend/app/page.tsx`, `frontend/components/SearchBox.tsx`,
`frontend/components/CategoryChips.tsx`, and `frontend/app/globals.css` (one CSS rule removed). Did **not**
touch `Header.tsx`, any `nav/*` component, the shared `brand-*` token definition, `components/ui.tsx`,
`components/JobCard.tsx`, or any other page.

## What changed

### `frontend/app/page.tsx`
- Headline cut to a single short sentence: "Our AI finds your best-fit jobs." (no colored span).
- Subtitle cut to one sentence (was a longer paragraph).
- Hero background simplified from the leftover dotted-grid pattern to a plain `bg-slate-50` panel.
- All `brand-*` (blue) classes removed: card hover border, "See all jobs" link now `text-slate-900 underline`.

### `frontend/components/SearchBox.tsx`
- All blue (`border-brand-100`, `border-brand-600`, `text-brand-700`, `bg-brand-600`) replaced with a
  monochrome palette: `border-slate-200` container, `border-slate-900`/`text-slate-900` for the active tab,
  `bg-slate-900`/`hover:bg-slate-800` for the primary action.
- **Every submit button now has a visible "Search" text label** next to its arrow icon (previously these
  were icon-only circular buttons with only an `aria-label`, violating the "no icon-alone buttons" rule).
- The inline notice (file-missing / CV-search-not-yet-available) switched from `Alert kind="info"` (which
  hardcodes literal blue in the shared `ui.tsx`, out of scope to edit) to `kind="warning"` (amber) — avoids
  blue without touching a shared file.
- Functional behavior unchanged: AI search and Filters still `router.push` to `/jobs?...` with the real
  query params; CV mode still requires a file before submitting.

### `frontend/components/CategoryChips.tsx`
- Trimmed from 8 chips to 5 (Tech, Finance, HR, Marketing, Sales) per "4-6, not 8+".
- Removed per-chip icons entirely — plain neutral gray pills now, matching "simplicity over decoration".
- Removed blue hover state (`hover:border-brand-300 hover:text-brand-700` → `hover:border-slate-400
  hover:text-slate-900`).
- Left `icons.tsx` untouched (see note below) — just stopped importing the now-unused category icons.

### `frontend/app/globals.css`
- Removed the `.bg-dot-grid` rule the previous agent added (now unused after the hero background was
  simplified). Not reworked into a subtler version — at 16px spacing / slate-300 dots behind hero text it
  read closer to "busy" than "subtle," and the brief said to just cut anything like that when in doubt.

### Left untouched on purpose
- `frontend/components/icons.tsx` — turned out **not** to be homepage-exclusive: `components/nav/
  PublicNav.tsx` imports `IconLightbulb`/`IconSearch` from it. Editing it would have reached into
  out-of-scope nav territory, so it was left as-is; `CategoryChips.tsx` simply no longer imports the unused
  category icons from it.
- `frontend/components/JobCard.tsx` — shared with `/jobs` and other pages, not homepage-exclusive. It still
  has `hover:border-brand-500` (blue, shows only on hover) and a `bg-brand-50/text-brand-700` match-score
  badge (only renders when `job.match` is present, which the anonymous public listing doesn't send). Flagged
  here rather than fixed, since the brief scoped this round to `page.tsx` + its exclusive components and
  said other pages/shared components get this treatment in a later round.
- `Header.tsx` / `components/nav/PublicNav.tsx` — explicitly out of scope. Still has blue: the "TalentMatch"
  wordmark (`text-brand-700`) and the "Create an account" button (`bg-brand-600`).
- Global `:focus-visible` outline color (`var(--color-brand-600)`, in `globals.css`, sitewide, pre-existing)
  — only shows on keyboard focus; left alone as a sitewide accessibility affordance, not decoration.

## Verification
- `docker compose up -d --build web` — built and started clean, `pfa5-web-1` healthy.
- Grepped `frontend/app/page.tsx`, `SearchBox.tsx`, `CategoryChips.tsx` for `brand-` after editing: **zero
  matches**.
- Used the `browser-automation` skill against `http://localhost/`:
  - Full-page screenshot confirms a clean, monochrome, generously-spaced layout: black headline, one-sentence
    subtitle, search box with 3 plain-text tabs, 5 neutral gray category pills, 3 value-prop cards, job grid.
  - Automated DOM color scan (computed `color`/`backgroundColor`/`borderColor` on every visible element,
    heuristic for "blue-ish") found blue **only** on the header logo/"Create an account" link — i.e. exactly
    the out-of-scope `Header.tsx` element, nothing in the homepage's own markup.
  - Confirmed the 3 tabs are labeled "AI search" / "Search by CV" / "Filters" (role="tab" in the a11y tree),
    and each mode's primary action renders as a real button with visible "Search" text (checked via
    accessibility snapshot, not just CSS).
  - Clicked "AI search", typed "developer", clicked Search → navigated to `/jobs?mode=ai&q=developer`,
    returned 30 real job results.
  - Clicked "Filters", typed "manager", clicked Search → navigated to `/jobs?q=manager` (0 results — no
    seeded job matches that keyword; filters path itself works, confirmed separately with other query terms
    during Task 5's verification).
  - Screenshotted the "Search by CV" tab: shows the file picker + a labeled "Search" button, not a bare icon.
  - No console errors beyond expected/unrelated noise (401 on `/api/auth/me` for a logged-out visitor, one
    pre-existing 404 unrelated to these files, and `net::ERR_ABORTED` Next.js RSC prefetch aborts from rapid
    scripted navigation — not real bugs).

## Known gap, not fixed this round
"Search by CV" has no real backend to call: the only CV-related public endpoint
(`/public/jobs/{slug}/extract-cv`) is scoped to a specific job's guest-apply flow, not an anonymous
homepage "find me jobs from my CV" search. The brief for this round was explicitly visual/copy-only ("not a
functional rewrite"), so this stays a styled "coming soon" placeholder, same as before. Flagging in case the
Boss intended Phase C3 (search-by-CV backend) to be built in the same pass — it was not, per the stated
scope.
