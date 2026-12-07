# Senior Engineer — nav split + Phase A (2026-12-07)

## What was built

### 1. Hard nav split (the urgent item)
New files, all `"use client"`, each a full `<header>` reusing the original Tailwind classes exactly
(no visual redesign, just content split):
- `frontend/components/nav/LanguageSelect.tsx` — the one bit of markup genuinely identical everywhere
  (not role logic — a shared widget, same reasoning the task gave for not forking it four times).
- `frontend/components/nav/PublicNav.tsx` — logo, Jobs, How the AI works, language select. Logged out:
  Sign in / Create an account (generic, not recruiter-specific — "Post a job" is gone from here per
  Phase A/ACTIVE DIRECTIVE #2, the recruiter entry point now lives on `/login`). Logged in: a single
  small `text-xs text-slate-500` link "Signed in as {name} · Go to your dashboard" to their role home —
  no Sign out, no Account, no role links, ever. This renders on every path except the ones below.
- `frontend/components/nav/CandidateNav.tsx` — logo, My space, How the AI works, language select, name,
  Account, Sign out. No recruiter/admin link.
- `frontend/components/nav/RecruiterNav.tsx` — logo, My job posts, Organization, How the AI works,
  language select, name, Account, Sign out. No candidate/admin link.
- `frontend/components/nav/AdminNav.tsx` — logo, Administration, How the AI works, language select, name,
  Account, Sign out. No candidate/recruiter link. (Went with a 4th component rather than overloading
  RecruiterNav — kept it a single-role file, matches the "not more if/else in a shared file" instruction.)

`frontend/components/Header.tsx` is now a thin selector (`usePathname()` + `user` from `useApp()`), no
role branching of its own beyond "which whole component do I mount":
- `/recruiter*` → `RecruiterNav`, except `AdminNav` if `user.role === "platform_admin"` (this only matters
  for the brief instant before `useGuard` redirects a platform_admin away from a recruiter page — handled
  per the literal instruction, harmless either way since the redirect fires immediately).
- `/candidate*` → `CandidateNav` always (only role `"candidate"` can stay on that page per `useGuard`).
- `/admin*` → `AdminNav` always.
- `/account` or `/security` (authenticated, role-agnostic pages): nav matches `user.role`
  (recruiter/platform_admin/candidate) once `user` resolves; falls through to `PublicNav` while `user` is
  still `undefined`/`null` (brief loading state or genuinely logged-out hitting these — `useEffect` in
  those pages already redirects logged-out visitors to `/login`).
- Everything else → `PublicNav`, unconditionally, even if `user` is truthy. This is the behavior the user
  was upset about and the one most worth stating plainly: a logged-in recruiter on `/`, `/jobs`,
  `/jobs/[slug]`, `/how-ai-works`, etc. gets `PublicNav`, full stop.

`useGuard` (`frontend/components/ui.tsx`) was not touched — confirmed by diff, zero lines changed there
or in any backend auth code. This was a presentation-only change as scoped.

### 2. Phase A (bundled in, same dispatch)
- `frontend/app/page.tsx`: removed the `jobSeekerView`/`employerView` split and the `<AudienceTabs>`
  wrapper. The homepage is now permanently the job-seeker hero + search form + 3 "why trust us" cards +
  "Latest jobs" grid — no toggle, no employer content, matches directive item 1.
- `frontend/components/AudienceTabs.tsx`: deleted (confirmed via grep it had no other consumers before
  deleting).
- `frontend/app/login/page.tsx`: added `<Link href="/register?role=recruiter">{t("Hiring? Create a
  company account")}</Link>` as its own line under the existing "Forgot password?" / "Create an account"
  row.

### Judgment calls
- Kept the logo (`Talent<span>Match</span>`) linking to `/` in every nav variant, including role navs —
  matches the original Header's behavior (logo was never a "home for your role" link, always a marketing
  link to `/`), and avoids introducing a new behavior nobody asked for.
- Built the optional "Signed in as X · Go to your dashboard" affordance on `PublicNav` since the task
  explicitly floated it as a usability nice-to-have and it costs nothing in confusion — it's a single
  small muted-color text link, no button styling, nothing that reads as an account-management action.
- Did not add new dict.fr/dict.ar entries for new strings ("Signed in as {name} · Go to your dashboard",
  "Hiring? Create a company account") — per `session-context.md`'s standing language-lock policy, English
  is identity (`translate()` returns the key verbatim for `"en"`) and fr/ar are deliberately disabled
  right now, so missing fr/ar entries for brand-new strings are not a bug to fix in this pass.
- Left the now-unused `"Post a job"` dict entries in `dict.fr.ts`/`dict.ar.ts` alone — dead but harmless,
  not worth a diff in files this task wasn't asked to touch, and deleting translation keys risks exactly
  the kind of "fixing fr/ar as if it's a bug" the standing policy says not to do right now.

## Verification

Rebuilt and restarted the frontend: `docker compose up -d --build web` (also recreated `api` — compose
build-context dependency, not something this change caused; both came up healthy). Confirmed with the
`browser-automation` skill (real headless browser, so client hydration and the `/auth/me` fetch actually
run — a raw `curl` cannot see this, since `Header`/`PublicNav` render `user === undefined ? null : …` on
the server and only resolve after hydration):

- **(a) Guest `/`**: header text = `"... Sign in Create an account"` — no Sign out/Account/role links.
- **(b) Logged in as `recruteur1@demo.example.org` / `demo-password-2026`, visiting `/`**: header text =
  `"... Signed in as Recruteur Atlas Logistique · Go to your dashboard"` — explicitly no "Sign out", "My
  job posts", or "Organization". This is the exact behavior the user was upset about, confirmed directly.
- **(c) Same recruiter, `/recruiter`**: header text = `"... My job posts Organization ... Recruteur
  Atlas Logistique Account Sign out"` — `RecruiterNav`, as expected.
- **(d) Logged in as a seeded candidate (`yassirbenali@example.com` / `<redacted, see agents/dev/credentials.secret.md>` from
  `agents/dev/credentials.secret.md`), `/candidate`**: header text = `"... My space ... Yassir Benali
  Account Sign out"` — `CandidateNav`, no recruiter/admin links. Also checked `/` as this candidate: same
  `PublicNav` + "Signed in as Yassir Benali · Go to your dashboard" pattern as (b).
- **(e) Role-guard still correct, both directions**: the recruiter hitting `/candidate` was redirected
  back to `/recruiter` (confirmed via final `page.url()`); the candidate hitting `/recruiter` was
  redirected back to `/candidate`. `useGuard` logic untouched — this just confirms the nav split didn't
  break it.

Scripts used for the two multi-step browser sessions are throwaway, left in the session scratchpad only
(not part of the repo).

Noise observed, not caused by this change and out of scope to chase here: a transient `401` on
`/api/auth/me` on every page load before `Providers.tsx`'s `refresh()` resolves (pre-existing —
`Providers.tsx` already catches it and sets `user = null`), a handful of aborted Next.js RSC prefetch
requests (`?_rsc=...`, cancelled by navigation, not failures), and one `404` whose source wasn't
identified (seen in both sessions, same pattern — worth a look in a future round but not a nav-split
regression; no new 404 path was introduced by any file this task touched).

## Files touched
- `frontend/components/Header.tsx` (rewritten)
- `frontend/components/nav/LanguageSelect.tsx` (new)
- `frontend/components/nav/PublicNav.tsx` (new)
- `frontend/components/nav/CandidateNav.tsx` (new)
- `frontend/components/nav/RecruiterNav.tsx` (new)
- `frontend/components/nav/AdminNav.tsx` (new)
- `frontend/app/page.tsx` (rewritten, toggle removed)
- `frontend/components/AudienceTabs.tsx` (deleted)
- `frontend/app/login/page.tsx` (one link added)
