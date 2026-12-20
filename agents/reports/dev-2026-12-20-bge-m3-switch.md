# bge-m3 embeddings: switch, recalibration, checks (2026-12-20)

Step 2 of `architect-plan-2026-12-19-bge-m3-and-ai-interview.md`. bge-m3 now runs in its own container (`embed`, one
copy of the model, ~2.0-2.7 GB RAM of its 4 GB limit; the whole stack fits the 6 GB Docker budget) and is used by the API and
the Celery worker through `EMBED_URL`. The platform now runs on `EMBEDDINGS_PROVIDER=bge-m3`.

## What was done
1. Built the embed image, started the service (model download ~53 min on this connection), tested it: 1024-d vectors
   (no vector migration), English and French descriptions of the same job score 0.66, unrelated jobs 0.42-0.47.
2. Backed up the database and `.env` first (kept outside the repo, in the session scratchpad).
3. Calibrated, switched `.env`, re-embedded all four tables (30 job versions, 102 candidate profiles, 187 applications,
   725 external jobs), rescored every application, compared before/after.

## Settings (and why)
| Setting | Old (hash) | New | Basis |
|---|---|---|---|
| `EMBEDDINGS_PROVIDER` | hash | bge-m3 | decision E |
| `SEM_LOW` | 0.05 | **0.51** | 75th percentile of irrelevant CV-job pairs |
| `SEM_HIGH` | 0.55 | **0.78** | 75th percentile of real applicant-vs-own-job cosines |
| `EXP_RELEVANCE_COS` | 0.6 (code) | **0.428** | Youden threshold, experience vs job, proxy labels |
| `AI_SEARCH_MIN_COS` (new) | - | **0.45** | between nonsense queries (max 0.39) and real ones (min 0.52) |

**A first attempt was wrong and corrected.** The tool's suggested band (0.51-0.61) and my wider one (0.42-0.62, calibrated on
CV-vs-job pairs across all occupations) both put the semantic sub-score at its maximum for 146 of 187 applications (78%,
before: 50), which would stop it separating applicants. Real applicants to a job are mostly relevant to it (median cosine
0.74), a different population from the calibration pairs (median 0.51). Recalibrated on that population: 28% at the cap,
4% at zero, mean semantic 0.70 (was 0.76).

## Measurements
- **Proxy-label calibration** (same occupation family from titles = relevant): AUC hash 0.645, bge-m3 0.657.
  Barely different; the labels are coarse and noisy, so this does not show a large gain.
- **Ranking, precision@10** (17 CVs with a detectable occupation family vs 320 jobs; random 0.135): hash 0.359,
  bge-m3 0.412. Small sample, difference inside the noise.
- **Synthetic benchmark `tm eval`** (300 candidates, 20 jobs; ground truth known): nDCG@10 hash 0.962 vs bge-m3 0.952,
  precision@3 0.983 for both, both far above BM25 (0.822 / 0.883), counterfactual gap 0 for both. On this benchmark
  (generated from the same templates, where lexical matching already works) bge-m3 is neither better nor worse.
- **AI search (live)**: 12 of 12 relevant queries (EN, FR and mixed) put the right job first; "maintenance technician" finds
  "Technicien de maintenance", "comptable" finds "Comptable" and "Accountant"; 6 of 6 nonsense queries return nothing.
- **Search by CV (live)**: a data-scientist CV gets Data Scientist / Ingénieur Data first; a maintenance-technician CV gets
  the maintenance and quality technician jobs first.
- **Effect on existing scores** (187 applications): mean total 75.6 -> 72.8; mean absolute change 4.9 points; 39 changed by
  more than 10; within each job the ranking correlation before/after is 0.81 on average (min -0.49). Expected when the
  embedder changes from lexical to semantic, but it is a real change in who ranks first, not a rounding effect.

## What this does and does not show
- bge-m3's clear, measured benefit is **cross-language matching** (English query or CV against French jobs and the reverse),
  which the hash provider cannot do, plus a clean cut-off for nonsense queries. On same-language, same-template data it
  is not measurably better.
- All ranking evidence is on proxy labels, 17 CVs, or synthetic data. The demo CVs were generated for their own jobs, so
  real CVs will have lower cosines than the 0.74 median used for `SEM_HIGH`. For a human-rated calibration:
  `tm calibrate-embeddings --export-for-rating pairs.csv`, rate about 60 pairs (0/1/2), then
  `tm calibrate-embeddings --pairs pairs.csv`.

## Behaviour to know
- There is **no fallback to hash vectors** if the embed service is down (mixing providers would corrupt rankings). Search:
  AI search now degrades to keyword search (tested). Scoring a new application fails and is retried by Celery.
- The answer-quality ML model was trained on hash vectors, so the safety guard switched it off at the switch; it was retrained
  on bge-m3 as `answer_quality_v2` (no LLM calls, 45 min on CPU). Same synthetic data and same split as v1:

  | | v1 (hash) | v2 (bge-m3) |
  |---|---|---|
  | strict test (new people AND new question families, n=479) | 89.1% | **98.1%** (CI 96.7-99.2) |
  | new topics only | 87.9% | 96.8% |
  | hand-written challenge set (36 answers, not from the generator) | 61.1% | **94.4%** (CI 86-100; rules 44.4%) |
  | chosen features | full (embedding adds ~0 over simple) | full, C=0.1 (family-grouped CV 98.3%) |

  With hash vectors the embedding added almost nothing; with bge-m3 it is what carries the gain, notably on text the generator
  never wrote (challenge set +33 points). Caveats: labels are synthetic, the challenge set is only 36 answers labelled by the
  developer, and real accuracy needs recruiter-rated interviews (`tm eval-answer-model --from-feedback`). The 9 errors on the
  strict test are all strong answers predicted as partial.
- Rollback: restore the previous `.env` values (hash, 0.05, 0.55), run `tm reembed`, rescore; or restore the DB dump.
- `AI_SEARCH_MIN_COS` may be left empty (falls back to `SEM_LOW`); an empty value in `.env` no longer crashes startup.

## LLM: local hybrid (same evening)
The OpenAI key used for testing was removed after it consumed real money. The app now uses a local Ollama model
(`phi3-tm` = phi3:mini with a 3072-token context so it fits in free RAM) only for question wording and external-job
extraction (`LLM_KINDS`). Everything that decides a score (rubric, requirement assessment, CV extraction) uses rules/ML.
Output is checked: questions must name their topic, extracted job fields must appear in the source text.
