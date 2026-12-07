# Architect plan — homepage/guest-apply/logo/KPI redesign (2026-12-07)

Verified every file named in the directive directly (not just the session-context summary). Corrections to
what the directive assumed, found while reading code:

- **No initials-avatar exists anywhere in the frontend** (`frontend/components/JobCard.tsx` has zero avatar
  markup, `grep` for "avatar"/"initials" across `frontend/` returns nothing). My 2026-11-29 plan's claim that
  this "already exists as a pattern" was aspirational, never built. Phase B/C must build it from scratch —
  small, but not free.
- `Organization` (`backend/app/models.py` line 57) confirmed has no logo field. `Document`
  (same file, line 159) is CV-shaped (`text`, `lang`, `method`, `quality`, `flags` — all parsing output) —
  reusing it wholesale for logos means a Document row forever holding meaningless `text=""`, `quality=0.0`.
  I recommend **not** reusing `Document`; see Phase B design below.
- CV documents are **never served publicly** today — the only existing "serve a stored file back" route is
  `backend/app/routers/jobs.py:355` `download_cv`, which is behind `org_context` auth (recruiter-only,
  audit-logged, blind-mode gated). Logos need a genuinely public, unauthenticated route — a deliberate new
  exception, not reuse of that pattern.
- `backend/app/routers/public.py`'s `/public/jobs` does only `ILIKE` text search — there is **no** semantic/AI
  search today. `backend/app/matching.py` (`recommend_jobs`, line 19-24) already does
  `JobVersion.embedding.cosine_distance(profile.embedding)` pgvector queries for logged-in candidates' "For
  you" feed — that exact pattern is reusable for a real "AI search" mode (see Phase C).
- `backend/app/ai/extraction.py`'s `extract_profile()` calls the LLM when a key is configured
  (`complete_json`, line ~11) with a rule-based fallback — it is **not free/instant**. This matters for the
  guest-apply redesign's cost tradeoff (Phase D).
- Confirmed per directive: `AudienceTabs.tsx` used only in `app/page.tsx` (line 2, 67); `/login`
  (`frontend/app/login/page.tsx` line 42) has only "Create an account" → `/register`, no recruiter-specific
  link; `ApplyPanel.tsx` (lines 71-89) shows the full form to every guest; `candidate/page.tsx` already has
  profile+CV+applications+recommendations and should not be rebuilt; `Header.tsx` (lines 13-20) shows
  "Jobs"/"How the AI works" to everyone and "Post a job" to logged-out visitors regardless of intent.
- `/org` GET/PUT and `/org/members` live in `backend/app/routers/auth.py` (lines 254-299), **not**
  `jobs.py` despite being recruiter-facing — found by grep after `jobs.py` initially looked empty of them.
  `/org/analytics` (`jobs.py:470-478`) is the best existing template for the new candidate-stats endpoint
  (Counter/groupby pattern).
- Alembic migrations are sequential, single-head (`backend/alembic/versions/0001`…`0004`); the next one is
  `0005_*.py`. No `migrations/versions` dir (that was a wrong guess) — real path is `backend/alembic/versions`.
- No charting library in `frontend/package.json`; the only existing chart-ish primitive is
  `frontend/components/ui.tsx`'s `Bar` (lines 16-27, a 0-100% CSS progress bar used for score sub-scores).
  Candidate KPIs should extend this low-tech pattern, not add a dependency.

---

## Phase A — Remove audience toggle + add recruiter link to login
**Size: S. Frontend only. No dependencies — do first, in parallel with anything.**

- `frontend/app/page.tsx`: delete the `jobSeekerView`/`employerView` split and `<AudienceTabs>` wrapper (lines
  11-68). Keep `jobSeekerView`'s hero + 3 value cards as the only homepage content (candidate-only by
  default, per directive item 1). The "Latest jobs" section (lines 70-80) stays, feeds into Phase C.
- `frontend/components/AudienceTabs.tsx`: delete the file (last consumer removed above).
- `frontend/app/login/page.tsx`: add a second link next to "Create an account" (line 42), e.g.
  `<Link href="/register?role=recruiter">{t("Hiring? Create a company account")}</Link>`. Confirmed
  `/register` already branches on `?role=recruiter` and login already redirects by role post-auth (lines
  22-23) — zero backend change, this is purely making an existing path discoverable from a new spot, not the
  held "company onboarding page" (that hold is about a dedicated marketing/intro page, unrelated).
- Leave `Header.tsx`'s "Post a job" CTA alone for now — that's Item 8 (topbar), a separate phase below with
  open questions.

## Phase B — Company logo: field + storage + upload + fallback avatar
**Size: M. Backend-first, then frontend. Blocks Phase C's "every card shows a logo" requirement.**

Concrete design (recommendation, with the alternative noted):

**Data model** — `backend/app/models.py`, `Organization` class (after line 68 `verified`): add
```python
logo_key: Mapped[str] = mapped_column(String(300), default="")
logo_mime: Mapped[str] = mapped_column(String(40), default="")
```
New migration `backend/alembic/versions/0005_organization_logo.py` (`down_revision = "0004"`), two
`op.add_column` calls on `organizations`, mirroring the style of `0004_password_changed_at.py`.

**Why not reuse `Document`/the CV pipeline (the other option the directive raised)**: `Document` carries
`text`/`lang`/`method`/`quality`/`flags` — all CV-parsing output that's meaningless for an image and would
sit there as dead `""`/`0.0` forever. It would also need `parse_stored()` to be *skipped* for logos (never
called), so "reusing the pipeline" would really mean reusing only the `Document` *table*, not its actual
value (parsing). Simpler and cleaner: reuse the two *functions* that generically apply to any uploaded file —
`services.antivirus()` (AV scan) and `app/storage.py`'s `put`/`get`/`delete` (the actual storage backend,
local-dir-or-S3) — without the `Document` row or `parsing.parse_document`/`extract_profile` at all. This is
the "direct image upload to the existing storage backend without going through CV-specific parsing" option
the directive explicitly floated, and it's the one I recommend.

**Upload endpoint** — `backend/app/routers/auth.py`, next to `update_org` (after line 265):
```python
@router.post("/org/logo")
async def upload_logo(file: UploadFile = File(...), ctx: OrgContext = Depends(org_context), db: Session = Depends(get_db)):
    if not ctx.is_admin: raise HTTPException(403, "Organization admin required")
    data = await file.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024: raise HTTPException(413, "Logo larger than 2 MB")
    kind = parsing.sniff(data, file.filename or "")          # from ..ai import parsing
    if kind not in ("png", "jpg"): raise HTTPException(415, "Logo must be a PNG or JPEG image")
    if antivirus(data) == "infected": raise HTTPException(422, "The file was rejected by the antivirus")  # from .. import services, or import antivirus
    if ctx.org.logo_key: storage.delete(ctx.org.logo_key)
    ctx.org.logo_key = f"logo/{ctx.org.id.hex[:2]}/{ctx.org.id.hex}.{kind}"
    ctx.org.logo_mime = parsing.ALLOWED[kind]
    storage.put(ctx.org.logo_key, data)
    return org_out(ctx.org)
```
(2 MB cap — deliberately tighter than the 10 MB CV cap; logos don't need OCR-scan sizes. `parsing.sniff`
already recognizes `png`/`jpg` by magic bytes (`backend/app/ai/parsing.py` lines 51-54) — reused as-is for
type validation, nothing else from that module is touched.) Also add `DELETE /org/logo` (clears
`logo_key`/`logo_mime`, deletes the storage object) for the "remove logo" case.

**Public serving endpoint** — `backend/app/routers/public.py`, new route:
```python
@router.get("/organizations/{slug}/logo")
def org_logo(slug: str, db: Session = Depends(get_db)):
    org = db.scalar(select(Organization).where(Organization.slug == slug))
    if not org or not org.logo_key: raise HTTPException(404, "Not found")
    return Response(storage.get(org.logo_key), media_type=org.logo_mime,
                     headers={"Cache-Control": "public, max-age=86400"})
```
This is deliberately a **new, narrow public exception** — unlike CV documents (always private), logos are
meant to be shown to anonymous homepage visitors, so a dedicated unauthenticated route is correct, not a
reuse of the recruiter-only `download_cv` pattern.

**Expose in the list payload** — `public_job()` in `public.py` (line 32-41): add
`"logo_url": f"/api/public/organizations/{org.slug}/logo" if org.logo_key else None` to the `organization`
dict. (Frontend's `api()`/`serverApi()` both prefix `/api` already — `frontend/lib/api.ts` lines 24, 51 — so
this path is directly `<img src>`-able from the browser via the existing Caddy/Next proxy, no extra config.)

**Frontend**:
- `frontend/components/JobCard.tsx` (`PublicJob` type, line 4-8): add `logo_url?: string | null` to
  `organization`. Render a new `frontend/components/Avatar.tsx` (new file, S): `<img>` if `logo_url` is set,
  else a deterministic-color circle with the org name's first letter (hash `organization.name` → HSL hue,
  pure CSS/inline style, zero dependency — matches the "cheap CSS avatar" idea from my 2026-11-29 plan, just
  actually building it this time).
- `frontend/app/jobs/[slug]/page.tsx`: same `Avatar` next to the org name in the job-detail header.
- `frontend/app/recruiter/org/page.tsx`: add a logo upload `<input type="file">` + preview + delete button
  next to the existing "Public profile" form (lines 26-32), posting multipart to `/org/logo`.

Dependency: Phase C's "every card shows a logo" item cannot land before this phase's `logo_url` field exists
in the API response — Phase C blocked on Phase B.

## Phase C — Homepage redesign: 3-mode search box + logo'd "Latest jobs" grid
**Size: L (the search box) + depends on Phase B (logos). Split frontend/backend.**

**C1 — Search box UI, 3 modes, M, frontend only.**
`frontend/app/page.tsx`: replace the current single `<form action="/jobs">` (lines 18-24) with a new client
component `frontend/components/SearchBox.tsx` (new file): a segmented control ("AI search" / "Search by CV"
/ "Filters"), each mode swapping the input's placeholder/helper text (per directive, "like a chat hint", not
silent behavior change) and the input itself (text query for AI search and Filters, a file picker for Search
by CV). Visual reference: the two Jobzyn screenshots the user attached (not available to me here — Senior
Engineer should ask the Boss to re-share them, or treat this as "functionally 3 modes, polish layout to
taste" and not block on pixel-matching).

**C2 — Real "AI search" semantic mode, M, backend.** Today `/public/jobs` only does `ILIKE` (confirmed,
`public.py` lines 51-55) — shipping "AI search" as just a relabeled text box would be dishonest. Reuse the
exact pgvector pattern already proven in `backend/app/matching.py` (`recommend_jobs`, lines 19-24): new param
or route, e.g. `GET /public/jobs?mode=ai&q=...` in `public.py`'s `search()` — when `mode=ai` and `q` is set,
`embed(q)` (from `..ai.embeddings import embed`, already imported project-wide) then
`.order_by(JobVersion.embedding.cosine_distance(query_emb))` instead of the `ILIKE` branch. Falls back to
today's `ILIKE` path when no embeddings provider is configured in degraded mode (same "degraded" convention
used everywhere else in this codebase, e.g. `services.score_application`).

**C3 — "Search by CV" mode, M, backend + frontend.** Upload a CV, get matching jobs back, no account created.
New endpoint, e.g. `POST /public/jobs/search-by-cv` (multipart `file`): reuses `parsing.parse_document` +
`ai.extraction.extract_profile` + `ai.embeddings.embed` (the exact same three calls `candidate.py`'s
`upload_cv`, line 60-82, makes) **without** calling `services.store_document` — parse in memory, embed, run
the same `cosine_distance` query as C2 against the resulting profile embedding, return job matches. Nothing
is persisted (no `Document` row, no `CandidateProfile`) — this is a one-shot, stateless match, same
reasoning as Phase D's preview step below. Rate-limit per IP (reuse `ratelimit.hit()`) since this invokes the
LLM extraction path.

**C4 — Logo'd job grid, S, frontend only, depends on Phase B.** `frontend/app/page.tsx`'s "Latest jobs"
section (lines 70-80) already renders `JobCard` — once Phase B lands, this is automatic (no page.tsx change
needed beyond what C1 already touches), since `JobCard` itself renders the `Avatar`.

## Phase D — Guest-apply redesign: drop the form, CV-only confirm flow
**Size: L. Both frontend + backend. Independent of B/C (different page, can run in parallel).**

**API contract decision** — recommendation: **ephemeral preview, not a draft application.**

Two options exist (as the directive flagged); I'm recommending the simpler one and naming the tradeoff
explicitly rather than hand-waving:

- **Option A (recommended): stateless preview, no persistence.** New endpoint
  `POST /public/jobs/{slug}/extract-cv` (multipart `file`): calls `parsing.sniff` → `services.antivirus()` →
  `parsing.parse_document` → `ai.extraction.extract_profile` **in memory**, writes nothing to DB or storage,
  returns `{full_name, email, phone}`. Rate-limited (`hit(f"extract:{ip}", 5, 3600)`) and Turnstile-gated at
  this step specifically, since this is the expensive call (OCR/LLM). The frontend (`ApplyPanel.tsx`
  rewrite, below) keeps the already-selected `File` object in React state across the two steps and
  **resubmits the same bytes** to the existing, unmodified `POST /public/jobs/{slug}/apply` endpoint at
  confirm time — so `create_application()` (`public.py` lines 98-128) needs zero changes. Guest never
  re-picks the file; it's held client-side between "preview" and "confirm" render states of one component.
  - Tradeoff: the CV gets parsed twice (once for preview, once inside `apply`'s `store_document`+whatever
    `process_application` later does) if the guest confirms — double LLM/OCR cost per successful guest
    application. Clean, no new DB table, no orphan-cleanup problem (nothing is ever written if the guest
    abandons the preview).
- **Option B (not recommended, noted for completeness): draft document + signed token.** Preview step calls
  `store_document` + `parse_stored` + `extract_profile` for real (one DB `Document` row, `storage.put`),
  returns extracted fields plus a short-lived HMAC-signed reference (same `hmac.compare_digest` pattern as
  `services._magic_sig`/`issue_magic_link`, lines 321-350). Confirm step verifies the signature and reuses
  the stored `Document` exactly like `candidate.py`'s `one_click` apply (line 155-159: `doc = db.get(...);
  data = storage.get(doc.storage_key)`), avoiding the double-parse. Real cost: a guest who previews and never
  confirms leaves an orphaned `Document` row + stored file forever — `services.purge_retention` (line 489-506)
  only purges `Application`s of closed jobs, **not** unattached `Document`s, so this introduces a genuine new
  cleanup gap that doesn't exist today. Only worth it if AI-cost-per-application becomes a real concern later.

**Frontend** — `frontend/components/ApplyPanel.tsx` rewrite for the `!user` branch only (today's full form,
lines 71-89, shown unconditionally to every guest): replace with
1. Step 1: single file input + "Analyze my CV" button → `POST /public/jobs/{slug}/extract-cv`.
2. Step 2 ("is this you?"): pre-filled, editable `full_name`/`email`/`phone` inputs from the response, plus
   the existing consent checkbox + `Turnstile` (kept, lines 81-86) + "Send my application" button → submits
   the held `File` + edited fields to the unchanged `POST /public/jobs/{slug}/apply`.
The authenticated-candidate branch (lines 62-70, one-click apply) is untouched — directive item 6 explicitly
says don't rebuild it. The "confirmation e-mail with tracking link" (`done.token`, lines 18-26) is unchanged
— directive explicitly says keep as-is.

## Phase E — Candidate KPIs
**Size: M. Both. Independent of B/C/D — can run in parallel with any of them.**

**What's actually aggregable** (confirmed from `backend/app/models.py`'s `Application`, lines 178-206):
`status` (`new|shortlisted|to_contact|interview|offer|hired|rejected|withdrawn`, with `FINAL =
{hired, rejected, withdrawn}` per `services.py` line 54), `submitted_at` (timestamp, always set),
`scored_at` (nullable). No per-application "accepted/rejected" booleans — "accepted" should map to `hired`
(or `hired`+`offer` depending on how granular the Boss wants it) and "rejected" to `status == "rejected"`
with `candidate_status()`'s `in_review`/`not_retained`/`interview`/`retained`/`withdrawn` simplification
(`services.py` lines 380-390) as the better candidate-facing vocabulary — reuse `candidate_status()` rather
than raw `status` so the KPI labels match what the candidate already sees elsewhere on their own page.

**Backend** — new endpoint, `backend/app/routers/candidate.py`, modeled directly on `/org/analytics`
(`jobs.py` lines 470-478, the closest existing pattern — group-by-status + count):
```python
@router.get("/stats")
def stats(user: User = Depends(candidate), db: Session = Depends(get_db), months: int = 6):
    apps = db.scalars(select(Application).join(Applicant).where(Applicant.user_id == user.id)).all()
    by_status = Counter(candidate_status(a) for a in apps)
    by_month = Counter(a.submitted_at.strftime("%Y-%m") for a in apps)  # last `months` months, client slices/fills gaps
    return {"total": len(apps), "by_status": by_status, "by_month": by_month,
            "this_month": sum(1 for a in apps if a.submitted_at.month == now().month and a.submitted_at.year == now().year)}
```
(Exact shape is a starting point for the Senior Engineer, not final — e.g. whether `by_month` needs
server-side zero-filling for empty months is a small decision to make while implementing, not an open
architecture question.)

**Frontend** — `frontend/app/candidate/page.tsx`, new section near the top (before or beside "My
applications", lines 77-89): a row of stat cards (total / this month / accepted / rejected — plain numbers,
cheap) plus a small bar breakdown reusing the existing `Bar` component's visual style
(`frontend/components/ui.tsx` lines 16-27) adapted for counts instead of percentages — no new charting
dependency, consistent with the rest of the codebase's low-tech-chart convention. A real month-over-month
trend line would need either a tiny inline SVG sparkline (doable with zero deps) or a library — flagged as an
open question below since it's a design-taste call, not an architecture one.

## Item 8 — Topbar for logged-in users
**Not designing a solution.** Per the session-context note, this needs the user's confirmation once something
concrete exists to show them.

Smallest reasonable first guess: re-reading `Header.tsx`, candidates logged in already see just
"Jobs"/"My space"/"How the AI works" plus "Account"/"Sign out" — "Post a job" is only shown logged-out. So
the premise that the header "shows recruiter marketing nav to logged-in candidates" may already be mostly
untrue. The only elements shown to everyone regardless of role are "Jobs" and "How the AI works" — whether
those count as something to hide for logged-in candidates is exactly the ambiguous call. **Do not touch
Header.tsx for item 8 without a concrete mock confirmed by the Boss/user.**

---

## Suggested execution order
1. Phase A (both halves independent, trivial, do immediately).
2. Phase B backend (model + migration + endpoints) → Phase B frontend (Avatar + JobCard + org settings) →
   unblocks Phase C's logo requirement.
3. Phase C1 (search box UI) can start immediately in parallel with B (it doesn't need logos to exist, only
   the grid below it does); C2/C3 (AI search, search-by-cv) are separable backend tickets, size M each —
   consider landing C1+C4(logos) first as a visible win, then C2/C3 as a follow-up if the Boss wants the "AI
   search" mode to be real rather than a styled no-op immediately.
4. Phase D — independent, different page/component, can run fully in parallel with B/C.
5. Phase E — independent, can run fully in parallel with B/C/D.

## Open questions for the Boss — Boss's decisions, recorded 2026-12-07

1. **Item 8 (topbar)** — holding per Architect's recommendation; Architect found the premise may already be
   mostly satisfied. **Boss needs the user to clarify what's actually wrong before building anything here.**
2. **Phase C's two screenshots** — the Boss (this session) actually saw them when the user attached them;
   will relay the relevant visual details directly when Phase C is dispatched, no need to re-ask the user.
3. **Phase C2/C3 "AI search" / "search by CV" scope** — **Decided: build the real version** (reuses proven
   `recommend_jobs` embedding infra, per Architect's own recommendation). Not a styled no-op.
4. **Phase D Option A vs B** — **Decided: Option A** (stateless preview, double-parse cost, no orphan-cleanup
   gap). Simpler, no new cleanup surface to maintain.
5. **Phase E's "accepted"** — **Decided: `hired` only.** "Offer" is still in-progress (candidate can decline,
   recruiter can withdraw) — only `hired` is truly "accepted."
6. **Phase B logo constraints** — **Decided: approved as proposed** (PNG/JPEG only, 2 MB cap, no SVG, to
     avoid extending `parsing.sniff`'s magic-byte allowlist with a text-based format).

### Critical files for implementation
- backend/app/models.py
- backend/app/routers/public.py
- backend/app/routers/auth.py
- backend/app/routers/candidate.py
- frontend/components/ApplyPanel.tsx
- frontend/components/JobCard.tsx
- frontend/app/page.tsx
- backend/app/services.py
