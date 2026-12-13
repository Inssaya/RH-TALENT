# Senior Engineer report — 2026-12-13 — PII redaction gap + AI search relevance threshold

Two independent backend fixes this round, per the Boss's brief. Both rebuilt into the live Docker
stack and verified for real (not just unit tests).

## Fix 1 — PII redaction gap (`backend/app/ai/guard.py`)

**Problem confirmed:** `redact_pii(text, name)` only stripped email/phone/URL/name before CV text
reached any LLM provider call (`ai/extraction.py:314`, `ai/scoring.py:138`). The README's compliance
claim ("Name, e-mail, phone and demographics never enter the score and are removed before any
provider call") was false for demographics: date of birth, nationality, marital status, and national
ID numbers passed straight through.

**Fix:** added four new `re.compile()` + `.sub()` pairs, same style as the existing
`_EMAIL`/`_PHONE`/`_URL`, applied in `redact_pii()` *before* `_PHONE` (so dates like `15-03-1990`
and CIN-like digit runs aren't swallowed by the broader phone pattern first, which would mislabel
them `[PHONE]` instead of `[DOB]`/`[ID_NUMBER]` — still redacted either way, just the wrong tag):

- `_DOB` → `[DOB]`: FR/EN/AR birth-date labels ("date de naissance", "né(e) le", "date of birth",
  "d.o.b.", "تاريخ الميلاد") plus their following ~40 chars; bare `DD/MM/YYYY`-style dates; bare
  ages ("32 ans" / "32 years old" / "32 yo"). Deliberately excludes "X ans d'expérience" / "X years
  of experience" (extremely common on CVs, not a DOB) via a negative lookahead — verified both that
  "32 ans" alone gets redacted and "3 ans d'expérience" survives untouched.
- `_NATIONALITY` → `[NATIONALITY]`: label-based (FR/EN/AR "nationalité/nationality/الجنسية: ...")
  plus a short common-nationality word list (marocain(e)/moroccan, tunisien(ne), algérien(ne),
  français(e), + a few more, plus Arabic equivalents مغربي/تونسي/جزائري).
- `_MARITAL` → `[MARITAL_STATUS]`: label-based (FR/EN/AR) plus common status words
  (célibataire/single, marié(e)/married, divorcé(e)/divorced, veuf/veuve, + Arabic equivalents).
- `_ID_NUMBER` → `[ID_NUMBER]`: Moroccan CIN pattern `[A-Za-z]{1,2}\d{5,6}` (e.g. `AB123456`,
  `A123456`) as a dedicated regex, plus generic CIN/"national id"/"id number" label-based fallback
  (FR/EN/AR).

**Gotcha caught before shipping:** an inline `(?i)` flag placed mid-pattern (not at string position
0) raises `re.error: global flags not at the start of the expression` on Python 3.11+. Fixed by
moving the flag to the very start of `_ID_NUMBER` and using scoped `(?i:...)` for the rest.

**Tests** (`backend/tests/test_ai.py`, extended the existing but too-narrow
`test_pii_is_redacted_before_any_provider_call`): added
`test_demographics_are_redacted_{french,english,arabic}`, `test_bare_cin_pattern_is_redacted_without_a_label`,
`test_years_of_experience_is_not_mistaken_for_an_age`. All pass, 88/88 total suite green.

**Live verification inside the rebuilt container** (`docker compose exec api python -c "..."`,
calling `redact_pii()` directly — the exact function both LLM call sites use): a CV with
`Né le 14/02/1992`, `Nationalité : marocaine`, `État civil : marié`, `CIN : BE984512`, name, email
and phone all came back fully masked (`[DOB]`, `[NATIONALITY]`, `[MARITAL_STATUS]`, `[ID_NUMBER]`,
`[NAME]`, `[EMAIL]`, `[PHONE]`) — confirmed none of the raw values appear in the redacted text sent
to the provider.

## Fix 2 — AI search has no relevance threshold (`backend/app/routers/public.py`)

**Problem confirmed:** the `mode=="ai"` branch of `search()` always returned exactly
`AI_MATCH_LIMIT=20` results ranked by cosine distance with no cutoff — a nonsense query returned 20
"matches" just like a real one, and the frontend's "I couldn't find anything for '...'" message
(`SearchBox.tsx`) could never trigger.

**Fix:** added a cosine-distance ceiling reusing the existing semantic-similarity calibration from
`backend/app/config.py` (`sem_low=0.05`, already used in `ai/scoring.py`'s `semantic` subscore and
indirectly by `matching.recommend_jobs`): `sem_low` is the cosine-*similarity* floor below which that
subscore is clamped to 0 ("not a real match"). pgvector's `cosine_distance` is `1 - similarity`, so
the equivalent distance ceiling is `1 - sem_low = 0.95`. Jobs beyond that distance are now excluded
via `.where(distance <= ai_max_distance)` in the same SQL query (no extra round-trip), before the
existing `.order_by(distance).limit(20)`.

**Verified live against the real stack:**
- Relevant query (`"developpeur python machine learning"`) → `total: 20`, top hits are genuine
  Data Scientist / Data Engineer jobs.
- Nonsense query (`"zzrqx wobble fluffy unicorn sandwich"`) → `total: 0`.
- Spot-checked a few moderately-relevant queries to confirm it's not just a 20-or-0 switch:
  `"infirmiere hopital"` → 2, `"comptable audit finance"` → 6, `"plombier chauffage"` → 0,
  `"avocat droit des affaires"` → 0 (no seeded jobs in those fields). Counts vary sensibly with
  actual relevance rather than being flat.

This makes the frontend's "I couldn't find anything for '...' — try different words" message
reachable for the first time (confirmed the string is still present and keyed off `total === 0` in
`frontend/components/SearchBox.tsx`).

## Rebuild / test infra

`docker compose up -d --build api worker beat` (took longer than usual this round — the initial
`up -d --build` call exceeded the tool's foreground timeout and moved to background; confirmed with
`docker images --format {{.CreatedSince}}` once the new image IDs actually appeared, then
`docker compose up -d api worker beat` again to recreate the containers from the new images — just
rebuilding doesn't recreate running containers).

`backend/tests/` and `pytest` were **not** present in the container (confirmed by checking first,
per the Boss's instruction) — copied tests in with `docker compose cp backend/tests api:/srv/tests`
and installed pytest with `pip install 'pytest>=8'` (not `pip install -e '.[dev]'`: that fails as the
non-root `app` user with `Cannot update time stamp of directory 'talentmatch_backend.egg-info'` since
`/srv` isn't chowned to `app`; the package is already installed from the image build, so a bare
`pytest` install is sufficient and avoids that permission error entirely).

Full suite: **88 passed**, 0 failed, run as `python -m pytest tests/ -q -p no:cacheprovider` with
`TEST_DATABASE_URL` built from the container's own `DATABASE_URL` env var (swapped db name only,
never read the password directly — `sed 's#/talentmatch$#/talentmatch_test#'`, anchored to end of
string since a naive substitution also matches the `talentmatch` login username earlier in the URL).

## Files touched
- `backend/app/ai/guard.py` — new `_DOB`/`_NATIONALITY`/`_MARITAL`/`_ID_NUMBER` regexes + `redact_pii()` update.
- `backend/tests/test_ai.py` — 5 new test functions.
- `backend/app/routers/public.py` — `mode=="ai"` branch gets a distance cutoff.
