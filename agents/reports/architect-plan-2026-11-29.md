# TalentMatch — prioritized implementation plan (post-seed-data reality check)

By: the Architect. Date: 2026-11-29.

Scope note up front: the audit (`agents/tester/seed-audit-2026-11-29.md`) was written before `seed-demo` ran, and some of its findings are already stale or already fixed. Re-verified against the actual code (not just the audit) before scoping. Key corrections:

- **Already done, don't redo**: `JobCard` component exists (`frontend/components/JobCard.tsx`) and is used on both `/` (`app/page.tsx`) and `/jobs` (`app/jobs/page.tsx`) — it renders city/country, remote badge, contract badge, match %, "Applied" chip, and matched-skills line. Basic pagination (prev/next) exists on `/jobs`. Header (`components/Header.tsx`) is global via `app/layout.tsx`, so "missing login/publish buttons on /jobs" is not reproducible — it's rendered on every route including `/jobs`. `not-found.tsx` already has a "back to home" button. Turnstile widget (`components/Turnstile.tsx`) is already wired into both `/register` and the apply form (`ApplyPanel.tsx`) — PLAN.md's S7 note is stale. `autocomplete` attributes are already set correctly on login/register/apply forms.
- **Still genuinely broken/missing** (verified by reading the actual files): no favicon/icon anywhere in the repo (`frontend/app/` has no `icon.*`/`favicon.ico`, `frontend/public/` is empty except `.gitkeep`) — confirmed, not stale. `/public/jobs` (list endpoint, `backend/app/routers/public.py`) does **not** return `skills_required` — `JobVersion.draft` is only attached in the single-job detail endpoint — so the "skill chips on job cards" idea needs a backend change, it can't be done frontend-only with current data. No sort/date-posted/experience/sector filter params on `GET /public/jobs` (only `q`, `city`, `remote`, `contract`, `page`). `Job.contract_type` enum is `permanent|fixed_term|internship|apprenticeship|freelance` — no PFE/"premier emploi" distinction; adding it is a backend enum/model change, not just a label. Password visibility toggle, strength meter, and a real Terms page genuinely don't exist. No company-logo concept anywhere (no field, no upload) — real logos are out of scope; an initials-avatar is pure CSS.

Given this, here's the re-scoped, re-prioritized plan.

---

## Phase 1 — Make it look alive / fix what's broken (frontend-heavy, mostly S, do first)

**1.1 Favicon + basic metadata polish** — S, frontend only
Files: `frontend/app/icon.png` (or `.svg`, Next.js app-router convention — auto-wires `<link rel="icon">`), maybe `frontend/app/opengraph-image.tsx`, `frontend/public/` (any static assets).
Why: zero branding anywhere right now; this is a 10-minute fix with outsized "looks like a real product" payoff, and it is not i18n (purely visual), so it's safe under the English-only constraint.

**1.2 Initials-avatar on `JobCard` and job detail header** — S, frontend only
Files: `frontend/components/JobCard.tsx`, `frontend/app/jobs/[slug]/page.tsx`.
Why: audit's "no images anywhere, feels bare" is still true. A colored circle with the company's first letter (deterministic color from `organization.name` hash) needs zero backend work and breaks up the current all-text list.

**1.3 Relative/freshness date on `JobCard`** ("2 days ago") — S, frontend only
Files: `frontend/components/JobCard.tsx` (uses `job.published_at`, already returned by `/public/jobs`).
Why: cheap trust signal (audit section 3, We Work Remotely pattern), data already available, no backend change.

**1.4 Pluralization / empty state polish** — S, frontend only
Files: `frontend/app/jobs/page.tsx` (the `t("{n} job(s)", ...)` string), `frontend/app/page.tsx` ("No job is published yet." state — now rare but still reachable with a filtered search that returns 0).
Why: audit called out "0 offre(s)" as awkward; in English it's `"{n} job(s)"` — still not real pluralization. Since we're English-only, this is just an `Intl.PluralRules`-based helper or a simple `n === 1 ? "job" : "jobs"` — not i18n infrastructure work, just a correctness fix to existing English text, so it does not violate the i18n hard constraint. Add a friendlier zero-results state (icon/message + "clear filters" link) distinct from the true-empty-homepage state.

**1.5 Homepage hero: two audiences** — M, frontend only
Files: `frontend/app/page.tsx`.
Why: audit 2.2 — hero text + search box only speaks to candidates-as-searchers while the three value cards below are 100% recruiter-pitch; there's no candidate CTA ("create a profile", "upload your CV"). Add a second CTA path in the hero or directly under it. Data already exists (30 jobs) so this is purely a layout/copy change, reuse existing `btn-primary`/`btn-secondary`/gradient classes.

**1.6 Value cards → clickable, candidate-facing card added** — S, frontend only
Files: `frontend/app/page.tsx`.
Why: the three cards ("Publish in 5 minutes", etc.) are static text with no link and are 100% recruiter-facing; audit flagged both. Link each to `/how-ai-works` or `/register?role=recruiter`; add a 4th candidate-facing card (transparent scoring / no ghosting).

---

## Phase 2 — Search & filters (mixed frontend+backend)

**2.1 Expose `skills_required` (and ideally `min_years_experience`) on the list endpoint** — S, **backend**
Files: `backend/app/routers/public.py` (`public_job()` / `search()` — attach `JobVersion.draft` fields the same way `job_detail` does, trim to required skills only for list payload size).
Why: blocking dependency for any "skill chips on cards" or "experience level badge" frontend work (section 2.3/4 of audit). Currently the join to `JobVersion` already happens in the `search()` query for full-text search — the data is one SQL round-trip away, just not projected into the response. Small, low-risk, test with existing `test_public_api`-style tests.

**2.2 Skill chips + experience badge on `JobCard`** — S, frontend only (depends on 2.1)
Files: `frontend/components/JobCard.tsx`.

**2.3 Sort + date-posted filter on `/jobs`** — M, split
Backend (S): `backend/app/routers/public.py` — add `sort` param (`recent` default / maybe `relevance` once `q` is set) — already sorts by `published_at desc`, so "recent" is free; add an optional `posted_within_days` filter (`Job.published_at >= now - N days`).
Frontend (S): `frontend/app/jobs/page.tsx` — add the `<select>` next to existing filters, URL-synced (search params already drive the whole page via server component — this pattern already exists, just extend it).
Why: audit 2.3 and section 4 item 6/8. Given only 30 demo jobs, true pagination/infinite-scroll is low value right now — keep the existing prev/next, just add sort/date.

**2.4 Category chips (by `Organization.sector`)** — M, split
Backend (S): `/public/jobs` — add `sector` filter param; `backend/app/routers/public.py` — `Organization.sector` already exists and is already joined, just not filterable. Consider a cheap new endpoint or reuse of existing data: `GET /public/jobs/sectors` returning distinct sectors with counts (or compute client-side from one extra query) for the chip list.
Frontend (M): `frontend/app/jobs/page.tsx` and a new small section under the homepage search for chips. Needs real sector values in the seeded data — check what `seed-demo` actually put in `Organization.sector` first (if it's empty/generic, this item is blocked until seed data is improved, flag to Boss).
Why: biggest visual "feels like Jobzyn" win per the audit, but it's genuinely gated on decent seed data diversity — verify before promising it.

**2.5 City autocomplete (static Moroccan city list)** — S, frontend only
Files: `frontend/app/jobs/page.tsx`, `frontend/app/page.tsx`, probably a new `frontend/lib/cities.ts` static list + a small combobox (no new dependency ideally — a `<datalist>` is the zero-JS option, a custom combobox is nicer but M instead of S).
Why: cheap, no backend change, data is static.

**2.6 PFE / Premier emploi contract types** — M, **backend** (deprioritized)
Files: `backend/app/models.py` (`Job.contract_type` is a free `String(40)`, not a DB enum — good news, no migration needed to add values), `backend/app/ai/jobs_ai.py` / wherever contract type is validated/extracted, `frontend/lib/labels.ts` (`CONTRACT` map), seed data.
Why: real audit insight (Moroccan market — stage/PFE are a huge category) but low priority: it only pays off once seed data actually has jobs tagged that way, and it's a demo-content problem as much as a code problem. Defer behind 2.1–2.5 and only do it if the Boss wants Moroccan-market realism specifically.

---

## Phase 3 — Trust & conversion (mostly frontend, one backend touch)

**3.1 `/how-ai-works` — table of contents + weighting visualization** — M, frontend only
Files: `frontend/components/Doc.tsx` (currently a flat list of `<section>` cards, no anchors), `frontend/app/how-ai-works/page.tsx`.
Why: audit 2.4 — "wall of text, no TOC, no weighting chart." The weighting numbers (skills 30%, requirements 25%, etc.) are already hardcoded as prose in the page content; reuse the existing `Bar` component (`frontend/components/ui.tsx`, already used elsewhere for score sub-scores) to render them as a real bar chart instead of a sentence. Add `id` anchors to `Section` + a small sticky-on-desktop TOC in `Doc.tsx`. Closing CTA row ("Post a job" / "See jobs") at the bottom — pure addition.

**3.2 "Verified organization" and freshness as real trust signals on job cards** — S, frontend only
Files: `frontend/components/JobCard.tsx` (already shows a checkmark for `organization.verified` — just needs more visual weight) — low effort, bundle with 1.2/1.3.

**3.3 NEW / Featured badges** — S, frontend-only if "NEW" = `published_at` within N days (reuse 1.3's date math); true "Featured" would need a backend flag (`Organization.verified` or a new `Job.featured` column) — **skip the backend flag for now**, ship "NEW" only, it's free.

**3.4 Real Terms of Use page + fix the consent-checkbox link** — S, frontend only (content-writing, not legal — flag to Boss that real legal review is still an owner-only item per `PLAN.md` §9)
Files: new `frontend/app/legal/terms/page.tsx` (mirror `frontend/app/legal/privacy/page.tsx` structure/`Doc` component), `frontend/app/register/page.tsx` and `frontend/components/ApplyPanel.tsx` (checkbox link currently points at `/legal/privacy` and claims to be "terms of use").
Why: audit flagged this as a legal gap, and it's still true — the checkbox text says "terms of use" but only links to the privacy page. Easy, real correctness fix.

---

## Phase 4 — Auth polish (frontend-only, backend only if 4.2 chosen)

**4.1 Password visibility toggle** — S, frontend only
Files: `frontend/app/login/page.tsx`, `frontend/app/register/page.tsx`, `frontend/app/reset/page.tsx`, `frontend/app/security/page.tsx` if it has a password field.
Why: confirmed still missing. Pure client-side `type="password"`/`type="text"` toggle + eye icon, no new dependency needed (inline SVG).

**4.2 Password strength meter / live validation** — S/M, frontend only
Files: `frontend/app/register/page.tsx`.
Why: confirmed still missing (`minLength={10}` is the only enforcement, no feedback). Pure frontend heuristic (length + character variety) is enough — no need for a library like `zxcvbn` unless the Boss wants a "real" strength score (that would add a dependency, bumping this to M).

**4.3 Optional CV upload at candidate registration** — L, **backend + frontend**
Backend: `backend/app/routers/auth.py` (register endpoint would need to accept multipart instead of pure JSON when role=candidate+file present, or a follow-up endpoint), reuse existing `store_document`/parsing pipeline from `backend/app/routers/public.py`/`candidate.py`.
Frontend: `frontend/app/register/page.tsx`.
Why: audit flagged "candidate tab asks for almost nothing." Biggest item in this phase — touches the apply/parsing pipeline and changes the register API contract, so it's realistically a separate work package, not a quick polish. Put this last and only if there's time after Phases 1–3, or explicitly schedule it as its own ticket.

**Not re-including**: "social sign-in" (audit item 17) — no OAuth provider is wired anywhere in the backend (`backend/app/routers/auth.py` has no hint of it), so this is a new integration, not polish; leave it out of this plan entirely unless the Boss wants to scope a separate OAuth work package.

---

## Phase 5 — Company onboarding flow (ON HOLD — do not start without an explicit order)

Added 2026-11-30 per direct user instruction. Company/recruiter accounts currently just use the existing
shared `/login` + `/register` (role=recruiter tab) — that stays as-is. Deferred until ordered:
- A dedicated page introducing the service to companies (beyond the brief shared homepage section).
- Any separate, company-specific account-creation/login experience (vs. today's shared forms).

Not sized/scoped yet — do that when the user actually orders it, not before.

## Explicitly out of scope for this plan (per hard constraint / already covered elsewhere)

- Any French/Arabic translation completeness, RTL logical-property fixes, or `check-i18n.py` work — blocked per `session-context.md`.
- 404 page's trilingual one-liner (`frontend/app/not-found.tsx` literally hardcodes "Page introuvable · Page not found · الصفحة غير موجودة") — touching this at all is i18n-adjacent; leave it exactly as is even though it reads oddly in an English-only product, since it's intentional during the FR/AR freeze, not a bug.
- `S6` (Arabic for recruiter/admin screens), `S8` (axe accessibility in E2E), ESCO import, annotation tooling, real Mistral/SMTP/S3 verification — already tracked in `PLAN.md` §9/§10 and are either i18n or owner-only/infra items, not this audit's territory.
- Job alerts, save-job, company pages, career blog, CSV/PDF export — audit's P3 "growth features"; real but large, multi-week scope. Not recommended for this pass; flag as a future phase if the Boss wants it.

---

## Suggested execution order for the Senior Engineer

1. Phase 1 complete (all S, low risk, immediate visual payoff, no backend coordination needed).
2. 2.1 (backend: expose skills on list endpoint) → 2.2 (frontend chips) → 2.3 (sort/date) → 2.5 (city autocomplete) → 2.4 (sector chips, **only after checking seed data actually has varied sectors**).
3. Phase 3 (3.1 is the biggest single item — budget it its own session).
4. Phase 4.1 and 4.2 (quick), then decide separately whether 4.3 (CV-at-registration) is worth a dedicated follow-up ticket given it changes an API contract.
5. Defer 2.6 (PFE/Premier emploi) unless the Boss specifically wants Moroccan-market realism in the contract taxonomy.

---

## Open questions for the Boss

1. **Seed data content for category chips (2.4)**: did not inspect what `Organization.sector` values `seed-demo` actually generated. If sectors are empty/generic/non-diverse, 2.4 either needs the seed script touched first or should be dropped. Worth a 2-minute DB check before the Senior Engineer starts 2.4.
2. **4.3 (CV upload at registration)** changes the `/api/auth/register` contract (multipart vs JSON) — should this be its own ticket/PR rather than bundled into "auth polish," given it's L-sized and touches the parsing pipeline?
3. **2.6 (PFE/Premier emploi contract types)**: worth doing at all right now, or purely deferred? It's a correct observation about the Moroccan market but has no seed-data payoff until jobs are tagged that way.
4. **3.4 Terms page content**: scoped as a placeholder/template page (mirroring the existing privacy-notice pattern), consistent with `PLAN.md` §9 which already says real legal review of privacy/terms/DPIA is an owner-only item. Confirm that's acceptable — i.e., writing a structurally real Terms page but not treating its wording as legally final.
5. Could **not** verify without a live stack: the audit's "homepage search submit behaviour" question — `app/page.tsx`'s form does `action="/jobs"` with `name="q"`/`name="city"`, which should map directly onto `/jobs`'s `searchParams`-driven filters (same param names), so likely already works, but not confirmed live. Recommend the Senior Engineer verify this before planning any hero rework (1.5).

### Critical files for implementation
- frontend/components/JobCard.tsx
- frontend/app/jobs/page.tsx
- frontend/app/page.tsx
- backend/app/routers/public.py
- frontend/components/Doc.tsx
- frontend/app/register/page.tsx
