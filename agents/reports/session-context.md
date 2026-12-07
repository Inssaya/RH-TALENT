# Shared context for sub-agents (Architect, Senior Engineer, Tester)

Written by the Boss (orchestrating Claude session) on 2026-11-29. Read this first — it's the ground truth
for what already happened in this session before you were spawned.

## Project
TalentMatch (repo `Inssaya/RH-TALENT`) — recruitment platform with explainable AI screening. Next.js
frontend + FastAPI backend + Celery worker/beat + PostgreSQL/pgvector + Redis + Caddy. Running locally via
Docker Compose at **http://localhost** (plain HTTP, `COOKIE_SECURE=false` — local dev only).

Repo root: `c:\Users\yassi\pfa5`. Read `README.md` and `PLAN.md` there for full architecture/status.

## Language policy — IMPORTANT
French and Arabic are **temporarily blocked, not removed**. `frontend/lib/locale.ts` now forces `"en"`
always; `Providers.tsx` `setLocale` refuses anything but `"en"`; the language `<select>` in `Header.tsx`
has the fr/ar `<option>`s present but `disabled`. Do **not** "fix" missing French/Arabic translations as
bugs right now — that's deferred on purpose. Do not delete any fr/ar dictionary entries or RTL logic.

## Fixes already made this session (don't redo these)
1. Cloned the repo, created `.env` (local HTTP test config, generated secrets).
2. **Bug found & fixed**: `frontend/public/` is empty and wasn't tracked by git, so it never came through
   the clone, breaking the frontend Docker build (`COPY --from=build .../public ./public`). Fixed with
   `frontend/public/.gitkeep`.
3. **Bug found & fixed**: the frontend Dockerfile's `HEALTHCHECK` used `wget http://localhost:3000/login`,
   which resolves to `::1` in the Alpine image and fails even though the app works. Changed to
   `127.0.0.1`.
4. **Bug found & fixed**: my first `.env` kept `.env.example`'s inline `# comments` after values (e.g.
   `CLAMAV_HOST=                     # set to "clamav"...`). Docker Compose takes everything after `=`
   literally, so `clamav_host` became a garbage string and crashed `socket.getaddrinfo` (IDNA error) on
   every file upload, including `seed-demo`. Rewrote `.env` with clean values, no inline comments.
5. Locked language to English (see above).
6. Ran `docker compose exec api python -m app.cli seed-demo` successfully — 10 fake companies × 3 jobs = 30
   jobs, candidates with CVs, and recruiter accounts now exist.

## Credentials (local test env only — never real)
- Admin: `admin@example.com` / see `.env`'s `ADMIN_PASSWORD` (do not hardcode the value in tracked files)
- Demo recruiters: `recruteur1@demo.example.org` … `recruteur10@demo.example.org` / `demo-password-2026`
- Candidates: created by `seed-demo` with synthetic data; create a fresh one yourself via `/register` if
  you need a clean candidate account to test with (this is your own local app — test accounts are fine).

## 2FA heads-up
Per `README.md`: admins and organization admins (incl. the demo recruiters, who are each their own org's
first user) must set up TOTP 2FA on first login and can't do anything else until they do. If you hit this:
the setup page shows the TOTP secret as text (not just a QR code) — read it, then compute a code with
`python -c "import pyotp; print(pyotp.TOTP('<secret>').now())"` (pyotp is already a backend dependency) and
submit it. This is testing your own local app, not bypassing anyone else's security. Candidates don't need
2FA. Save any TOTP secrets you generate under `agents/<your-role>/` so you (or the next session) can log
back in — do not put them in any file that looks like it'll be committed carelessly.

## Update — 2026-11-30, round 2 (continuous improvement loop now running)
Since the first round: the job-detail 500 crash is fixed (null-guarded missing `missions`/etc. in
`app/jobs/[slug]/page.tsx`), the fr/ar lockout TypeScript bug is fixed and `web` is rebuilt (site now
genuinely serves English only), **2FA is now opt-in/off-by-default for every role** (nobody is locked out
anymore — `backend/app/deps.py::totp_required()` always returns `False`), and **100 real candidate accounts
with parsed CVs** exist (seeded via `app.cli seed-cv-accounts`, password in `agents/dev/credentials.secret.md`).
Known pre-existing bug, not yet fixed: CV `title` extraction comes out as `"C O N T A C T"` in degraded
(no-API-key) mode — flag it again if still true, don't re-report it as new.

The Boss has started a continuous **find → fix → review → re-verify** loop per the user's explicit
instruction: this project is never "done" — every round, re-audit for real problems, even areas that
looked fine before, and report back honestly, including small/cosmetic things.

## SCOPE CHANGE, 2026-12-07 (later still) — Phase B (company logos) is CANCELLED, Phase C1 reprioritized
The user explicitly descoped company logos: **do not build the logo field/upload/storage backend at all**.
Job cards (and anywhere else an org "logo" was planned) show just the company **name** — no logo image,
no placeholder upload system, nothing to build here. If a visual placeholder is wanted at all, a single
shared static icon reused for every company is acceptable, but per the user's own words "the name is
enough" — simplest is to just not render a logo element. This removes Phase C's dependency on Phase B
entirely (Architect's plan had C4 blocked on B — that dependency no longer exists).

Also clarified: the homepage hero must lead with a hook headline, then **immediately** the 3-mode search
box (AI search / Search by CV / Filters) as the dominant, prominent element — not a plain two-field form
under generic hero text. Headline direction from the user: something hook-y in the spirit of "our AI finds
you the best matching jobs" (exact wording is a copy polish, not a literal requirement). This is
Architect's Phase C1 (search box UI) + C2 (making "AI search" real, reusing the proven `recommend_jobs`
pgvector pattern — already decided by the Boss to be the real version, not a styled no-op) — dispatch these
together now. Phase C3 ("search by CV" mode's backend) and the value-prop cards' exact placement can follow
in a later round; don't block on them.

A real LLM is now configured and confirmed working (OpenAI, `gpt-4o-mini` — `gpt-5-mini` 403s on this
account, likely a model-tier access restriction, not a key/integration problem; `gpt-4o-mini` returned a
genuine generated response, confirmed by the Boss directly). Don't assume `MISTRAL_API_KEY`/`LLM_MODEL`
being set means Mistral specifically — this project's LLM client is OpenAI-API-compatible and is now
pointed at OpenAI via `MISTRAL_BASE_URL` (field names say "mistral" for historical reasons, they're really
just "the configured provider").

## URGENT ADDITION, 2026-12-07 (later same day) — role separation + nav split, do this FIRST
The user is frustrated that the topbar/nav is one shared component (`frontend/components/Header.tsx`,
rendered globally via `app/layout.tsx`) with conditionals for every role, and wants hard separation: nothing
"common" between candidate and recruiter experiences. Boss verified directly (grep, not guessing): exactly
7 pages call `useGuard(role)` — `admin/page.tsx` ("platform_admin"), `candidate/page.tsx` ("candidate"),
`recruiter/page.tsx`, `recruiter/jobs/[id]/page.tsx`, `recruiter/jobs/new/page.tsx`,
`recruiter/applications/[id]/page.tsx`, `recruiter/org/page.tsx` (all "recruiter") — access control itself
is already correctly enforced (useGuard already redirects a wrong-role logged-in user away, per the
2026-11-30 fix). **This is a nav/presentation problem, not a security hole.**

Required design:
1. **Public pages** — `/`, `/jobs`, `/jobs/[slug]`, `/how-ai-works`, `/help`, `/legal/privacy`, `/login`,
   `/register`, `/forgot`, `/reset`, `/track`, `/track/[token]`, `/verify`, 404 — reachable by anyone via
   direct URL, no login required. These must show a **neutral "no-account" nav**: logo, Jobs, How AI works,
   Help, language select, Sign in / Create account — **no account-specific elements at all, even if a
   session cookie happens to exist** (e.g. a recruiter who pastes a job URL should see the plain public nav,
   not their recruiter nav).
2. **Role-gated pages** (the 7 above) — each gets its own dedicated nav, not one shared component with
   role branches: a CandidateNav, a RecruiterNav, an AdminNav (admin can reuse RecruiterNav's shape with
   admin-specific links if that's cleaner).
3. **`/account`, `/security`** — authenticated, role-agnostic (any logged-in role can reach these). Show
   whichever nav matches the user's actual role (not the public nav, not a 4th variant).
4. Implementation approach: split `Header.tsx`'s internals into small presentational components
   (`PublicNav`, `CandidateNav`, `RecruiterNav`) and have a thin selector decide which one to render based on
   the current route + `user` state — this does **not** require restructuring the app into Next.js route
   groups/folders (a much bigger, separately-riskier change); picking the right nav per route is enough to
   satisfy "no shared things between roles" at the presentation layer, since access control is already solid.

Bundle this with the already-approved Phase A from the homepage-redesign plan (remove `AudienceTabs.tsx`,
add a "Hiring? Create a company account" link — this now naturally lives in the public nav's own
login-adjacent content, same files, same dispatch).

## ACTIVE DIRECTIVE, 2026-12-07 — supersedes the generic find/fix loop for now
The user gave a major product-direction change. The generic "Tester finds bugs → Dev fixes → repeat"
continuous loop is **paused** — all agents should work on this instead until the Boss says otherwise. Full
requirements and the Boss's own code investigation are in `agents/reports/architect-plan-2026-12-07-homepage-redesign.md`
once the Architect produces it; this note is the raw brief for whoever plans/builds it.

1. **Remove the audience-toggle homepage entirely** (`frontend/components/AudienceTabs.tsx`, used in
   `frontend/app/page.tsx`). The user explicitly rejected it: `/` should be **candidate-only by default**,
   no "I'm looking for a job / I'm hiring" picker at all.
2. **Recruiter entry point moves to login, not the homepage.** Login already redirects by role correctly
   after auth (`frontend/app/login/page.tsx` — confirmed, no change needed there). `/register` already has
   recruiter vs candidate tabs (confirmed, no change needed). What's missing: the login page itself has no
   visible "I'm a recruiter" link — `/login`'s only account-creation link is a generic "Create an account".
   Add a clear, separate recruiter entry point on `/login` (e.g. "Hiring? Create a company account" →
   `/register?role=recruiter`).
3. **New homepage design**, inspired by the two screenshots the user attached (Jobzyn): a search box with
   three selectable modes — "AI search" / "Search by CV" / "Filters" — and selecting a mode should change
   placeholder/helper text shown inside the box (like a chat hint), not just silently switch behavior.
   Below the search box: a "Latest jobs" grid, matching `JobCard` today but **every card must show the
   employer's logo** so users recognize companies at a glance.
4. **Company logos don't exist in the data model at all** (confirmed: `backend/app/models.py`'s
   `Organization` class has no logo/image field whatsoever). This needs a real field + upload mechanism
   (reuse the existing document/file storage pattern already used for CVs) + a sensible fallback
   (initials-avatar, already exists as a pattern per the Architect's first plan) for orgs without one.
5. **Guest (unauthenticated) apply flow must drop the form.** Confirmed current behavior in
   `frontend/components/ApplyPanel.tsx`: guests currently see a full form (full name, e-mail, phone, CV
   file, consent) — exactly what the user doesn't want. Desired: guest opens a job, uploads **only a CV**,
   backend extracts name/e-mail/phone from it (reuse the existing CV-extraction pipeline already used for
   candidate profiles), shows those back as an editable **confirmation step** ("is this you?"), guest
   confirms/edits, submits. The "confirmation e-mail with tracking link" already exists and should be kept
   as-is — that part already works correctly, don't rebuild it.
6. **Authenticated candidates already work roughly as wanted**: profile holds the CV/info once
   (`frontend/app/candidate/page.tsx`, confirmed has profile edit + CV upload + applications list +
   recommendations already), applying elsewhere is one click reusing the stored profile+CV — this already
   matches what the user asked for, don't rebuild it, just keep it.
7. **Candidate profile page needs new KPIs**: total applications this month (and filterable), how many
   accepted vs rejected, shown as a graph and/or numbers. This is a net-new feature — no candidate-facing
   stats/analytics exist today (only recruiters have an analytics tab). Needs a new backend aggregation
   (count applications by status/date for the current user) and a frontend chart/stat-card section on
   `frontend/app/candidate/page.tsx`.
8. **"Modify the topbar in the user page"** — the user said this with no further detail. Best-effort
   interpretation pending confirmation: once a candidate is logged in, the header (`Header.tsx`) should
   probably stop showing the generic marketing nav (e.g. "Post a job") and show candidate-relevant links
   instead. Flag this specifically as needing the user's confirmation once there's something concrete to
   show them — don't over-build speculative nav changes.

This is a multi-session piece of work (new DB field + migration, new backend endpoints, several rewritten
frontend pages) — plan it in phases, don't try to land it all in one dispatch.

## HOLD — explicit user instruction, 2026-11-30: do not build this without a direct order
Company/recruiter accounts currently just log in with email + password via the existing `/login` and
`/register` pages — that's fine and final for now. The user explicitly does **not** want, yet:
- A dedicated company-facing "introduce our service" / marketing page (beyond the brief shared "For
  employers" section on the homepage, which already exists — don't expand it).
- Any revamp of the company account-creation or login flow/UX (Architect plan Phase 4 auth-polish items
  4.1/4.2 are about the existing shared login/register forms, not a new company-specific flow — those are
  still fine to do; a *separate* company onboarding experience is what's on hold).

This is tracked as a future phase in the Architect's plan, explicitly marked "wait for explicit order."
**Nobody — Architect, Senior Engineer, or Tester acting on findings — should start building a dedicated
company onboarding/intro flow in this loop until the user says so directly.** If the Tester flags the lack
of one as a finding, that's fine to report, but it is not an auto-approved fix.

## The audit report that started this
A full front-end audit (`agents/tester/seed-audit-2026-11-29.md`) was done manually before seed data
existed, so jobs lists were empty everywhere. That's no longer true — re-verify everything against it now
that real data exists, and look for new issues it couldn't have seen (job cards, filtering with real
results, pagination, etc.).

## Reporting
Write your output as a dated markdown file in `agents/reports/` (e.g. `agents/reports/tester-2026-11-29.md`).
Keep a short running memory file for yourself in your own folder (`agents/<role>/memory.md`) with durable
learnings — not full transcripts, just what you'd want to know next time. The Boss (this orchestrating
session) reads everything in `agents/reports/` and `agents/*/memory.md` and combines it into the final
report and next orders.
