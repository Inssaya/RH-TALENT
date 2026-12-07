# Senior Engineer report — AI search (Phase C1+C2) + guest-apply CV-only confirm flow (Phase D)
2026-12-07

Scope: Architect's Phase C (C1 search box UI + C2 real AI search; C3/C4 skipped per Boss) and Phase D
(guest-apply redesign, Option A). Scope change honored: **no company logos anywhere** — job cards and the
org reference everywhere still show name + verified checkmark only, nothing else.

## 1. Homepage hero + 3-mode search box

- `frontend/app/page.tsx`: hero now leads with the headline `"Our AI finds you the best matching jobs."`
  immediately followed by `<SearchBox />` as the hero's dominant content (replaces the old plain two-field
  form). "For job seekers" 3-card section and "Latest jobs" grid are unchanged below it.
- New `frontend/components/SearchBox.tsx` (client component): segmented control (`role="tab"`) with "AI
  search" / "Search by CV" / "Filters". Each mode swaps both the helper text above the input and the input
  itself:
  - **AI search**: text box, submits to `/jobs?mode=ai&q=...`.
  - **Filters**: text box + city box, submits to `/jobs?q=...&city=...` (same contract the old homepage form
    already used — `/jobs` page is untouched).
  - **Search by CV**: file picker + "Find my jobs" button. Backend for this mode (Architect's C3) is
    explicitly out of scope this round; submitting shows an inline "Search by CV is coming soon" message —
    no fake network call, no silent no-op pretending to search.
- No logo/avatar markup added anywhere (`JobCard.tsx` untouched).

## 2. Real AI search (backend)

`backend/app/routers/public.py`'s `GET /jobs` (now `/public/jobs`) gained a `mode` query param. When
`mode=ai` and `q` is non-empty: `embed(q)` (`ai.embeddings.embed`, works with the default `"hash"` provider
— no LLM dependency) then `.order_by(JobVersion.embedding.cosine_distance(query_emb))`, the exact pattern
`matching.recommend_jobs` already uses for the candidate "For you" feed. Falls back to the existing `ILIKE`
path for every other case (no `mode`, or `mode=ai` with an empty `q`).

**Verified for real**, against the 30 seeded jobs:
- `GET /public/jobs?mode=ai&q=data+engineering+job+in+Casablanca` → top results: "Ingénieur Data" (x3),
  "Data Scientist" (x3) — genuinely relevant despite the query being a full natural-language sentence.
- The same query with `mode` omitted (plain `ILIKE`) → **0 results** (no job literally contains that
  sentence as a substring). This is the concrete "not a styled no-op" proof the Boss asked for.

## 3. Guest-apply redesign (drop the form, CV-only confirm flow)

New `POST /public/jobs/{slug}/extract-cv` (multipart `file`) in `public.py`: parses the CV **in memory
only** — `parsing.sniff` → `services.antivirus` → `parsing.parse_document` → `ai.extraction.extract_profile`
— no `Document` row, no `storage.put`, nothing persisted. Rate-limited `hit(f"extract:{ip}", 5, 3600)`,
Turnstile-gated (`_turnstile()`, the same helper `/apply` already uses — no-op locally since
`TURNSTILE_SECRET` is empty in this env). Returns `{full_name, email, phone}`.

`frontend/components/ApplyPanel.tsx`'s guest (`!user`) branch rewritten into two steps, holding the picked
`File` in component state across both:
1. File input + "Analyze my CV" → calls `extract-cv`.
2. "Is this you?" — pre-filled, editable `full_name`/`email`/`phone` + existing consent checkbox + Turnstile
   + "Send my application" → resubmits the **same held File** + the (possibly edited) fields to the
   unmodified `POST /public/jobs/{slug}/apply`.

The authenticated-candidate one-click branch and the confirmation e-mail/tracking-link behavior are both
untouched, as instructed.

**Verified for real** against `seed-data/my-portfolio-showcase/cv-dataset/`:
- `ai-agri__*` CVs (3 tried) all extracted to empty `full_name`/`email`/`phone` — checked directly with
  `parsing.parse_document`: these particular files contain no `@` anywhere in their extracted text at all.
  Pre-existing property of those seed files, not a bug in the new endpoint.
- `ai-rl__amine-lamrani...` and `finance-vc__nissrine-bouabid...` CVs extracted full name, email and phone
  correctly.
- `llm_calls` table confirms the extraction genuinely used the LLM: `kind=cv_extract, model=gpt-4o-mini,
  ok=true, degraded=false`. Note: `full_name`/`email`/`phone` are always rule-based regex inside
  `extract_profile` regardless of LLM availability (the LLM prompt doesn't request them) — the LLM only
  improves skills/experience/title/summary, which this endpoint doesn't return, so extract-cv's contact-field
  quality is unaffected by the new OpenAI key, as expected.
- Rate limit confirmed empirically: a quick loop of 8 calls got the first few through, then `429 Too many
  attempts, please retry later` for the rest.
- Full end-to-end flow: `extract-cv` on `ai-rl__amine-lamrani...` → `apply` with the same file + extracted
  fields → got back a tracking token → `GET /public/track/{token}` showed `"processing":"scored"`, a real
  scored application, confirming nothing about the existing apply/scoring pipeline broke.

## Verification

- `docker compose up -d --build api worker beat web` — rebuilt and healthy (took ~35-40 min wall clock this
  round; see `agents/dev/memory.md` for the gotchas hit along the way).
- Browser-automation check of `http://localhost/`: headline + 3 tabs present, clicking "Search by CV"
  swaps in the file input + "Find my jobs" button, "For job seekers" cards and "Latest jobs" grid still
  render, `jobCardImgCount: 0` (no logo images anywhere), zero console errors (one unrelated pre-existing
  404 for `/favicon.ico`, not introduced by this work).
- Backend test suite: copied fresh `backend/tests` into the `api` container, installed `pytest`, ran against
  `talentmatch_test` — **166 passed**, 0 failed.

## Files touched

- `backend/app/routers/public.py` — `mode=ai` search branch, new `extract-cv` endpoint.
- `frontend/components/SearchBox.tsx` — new.
- `frontend/app/page.tsx` — hero rewrite.
- `frontend/components/ApplyPanel.tsx` — guest branch rewritten into the two-step flow.

## Known limitation (flagged, not fixed — out of scope)

The single Turnstile widget in `ApplyPanel.tsx` is mounted once for the whole panel; its token is reused for
both the `extract-cv` call and the `apply` call. This is harmless right now (`TURNSTILE_SECRET` is empty
locally, so `_turnstile()` is a no-op server-side), but real Cloudflare tokens are single-use — if Turnstile
is ever actually turned on in this environment, the confirm step would need its own fresh widget/token
rather than the carried-over one from step 1.
