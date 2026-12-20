# AI interview v0 + answer-quality ML model v1 (2026-12-20)

Branch `claude/wonderful-maxwell-uhloge`. Steps 3 and 4 of the plan in `architect-plan-2026-12-19-bge-m3-and-ai-interview.md`.
Step 2 (bge-m3 container + re-embed + recalibration) is **not finished**: the embed image needs the torch wheel and a
2.3 GB model on a network that gives ~20-100 kB/s, so it did not complete. Everything below runs on the hash embeddings.

## What exists now

**Interview (recruiter-triggered only, English and French)**
- The recruiter presses "Invite to an AI interview" on an application (`POST /applications/{id}/interview/invite`). Nothing is
  sent automatically, so the `/how-ai-works` promise holds. The invitation links to `/track/<token>/interview`.
- Questions come from the CV's gaps (`ai/interview.py`): requirements judged partial/absent, required skills listed without
  context or missing, unknown experience, plus 2 shared questions. Max 9 gap questions. The LLM only sees job-side labels
  (no candidate data); without an LLM the same gaps use fixed templates.
- The candidate must consent (separate, optional consent for "ratings may improve the model"), answers in writing, can skip.
- Rating (`ai/interview_eval.py`): LLM rubric (correctness/completeness/depth 0-5, "practical" yes/no, exact quotes that must
  really appear in the answer) or, if the LLM is down, a rule-based fallback marked "needs review". Hard caps: short answers,
  unverified quotes, text aimed at the grader. Empty answers are "none", never a zero-score punishment.
- Score (`ai/interview_scoring.py`): rule table CV state x interview level -> credit (verified 1.0, practical supported
  0.85, practical claimed 0.50, knowledge only 0.40). The interview can only add credit, never lowers the CV's, never rejects.
  Interview weight is `0.20 * share answered * confidence`, so at most 20%. Re-applying is idempotent (baseline stored).
- Recruiter view (`components/InterviewPanel.tsx`): questions, answers, AI ratings with verified quotes, effect on the score,
  the ML second opinion (flagged when it differs), and "confirm the AI rating" / "your rating 0-5" per answer. A recruiter
  rating replaces the AI rating and, only with the candidate's consent, is stored in `answer_feedback`.
- Erasure and export include interview data; blind mode redacts transcripts.

**ML model (`backend/app/ml/`)**
- `dataset.py`: 1,000 synthetic candidates x 9 answers = 9,000 answers, EN+FR, 30% strong / 40% medium / 30% weak
  candidates with mixed answer quality, 12 job families. A label follows a fixed rule from the answer's components
  (ownership + specifics + outcome/difficulty = strong...). Length is decoupled from quality on purpose.
- `features.py`: answer embedding + 2 cosines + 17 readable features. `train.py`: scikit-learn logistic regression, picks
  full vs compact features and C by cross-validation grouped by question family. Exports JSON weights;
  `inference.py` serves them with numpy only (no training while serving applications) and returns nothing if the model's
  embedding provider differs from the platform's.
- One command: `tm train-answer-model [--llm-sample 150]`; real-data check: `tm eval-answer-model`.
- Admin page, new tab "ML model": version, training date, dataset, metrics table, confusion matrix, comparisons,
  real-feedback counter. Endpoint `GET /admin/ml-model`.

## Results (model `answer_quality_v1`, hash embeddings)

Held-out data: 20% of candidates AND 3 of 12 question families never seen in training.

| Test set | n | Model | Simple features only | Rule-based rater | Majority class |
|---|---|---|---|---|---|
| Training data | 5,414 | 100% | 90.3% | | |
| New candidates, known topics | 1,321 | 100% | 90.0% | 49.4% | 37.9% |
| Known candidates, new topics | 1,786 | 87.9% | 86.6% | 50.9% | 37.4% |
| **New candidates and new topics (strict)** | **479** | **89.1%** (95% CI 86.2-92.1), macro-F1 0.893 | 90.2% | 52.8% | 39.0% |
| 36 hand-written answers (not made by the generator) | 36 | 61.1% | | 44.4% | |

Strict-test confusion matrix (rows true weak/partial/strong, columns predicted): `[[145,1,0],[21,158,8],[0,22,124]]`.

LLM rubric (gpt-4o-mini, the provider configured in `.env`; 186 synthetic answers sent, no personal data), same answers:
- strict-test sample (150): model 88.7%, LLM rubric 36.7%.
- hand-written set (36): model 61.1%, LLM rubric 55.6%.

## How to read these numbers (honest version)

- **The labels are synthetic.** They come from the generator's own rule. 89% means the pipeline works and the model
  generalises to new candidates and new topics *within that generator's style*. It does not mean 89% on real candidates.
- The model is much better than the rules rater and the LLM on the synthetic set partly because it was trained on exactly
  that definition of quality; the LLM judges by its own scale and fixed thresholds. The LLM's 36.7% is not evidence that
  the LLM is bad. The fairer comparison is the hand-written set: 61% vs 56% on 36 answers, a difference that is not
  statistically meaningful.
- **Hash embeddings add almost nothing**: simple features alone get 90.2% on the strict test; the full model overfits topic
  words (100% on training topics, 88% on new topics). bge-m3 may change that; retrain with the same command once it runs
  and keep whichever variant wins on unseen topics (the script decides, and records the embedding provider so a mismatch
  switches the model off instead of giving nonsense).
- 61% on hand-written answers is the realistic warning: the model leans on generator phrasing. Real accuracy needs
  recruiter-rated real interviews. The 5-10 real interviews planned for the teacher are the first real test:
  `tm eval-answer-model` compares the model and the AI rubric against recruiter ratings once there are >= 5 (>= 30 to trust).

## Verified

- Tests: 183 passed (23 interview tests incl. end-to-end flow, rating->feedback only with consent, erasure, access rules;
  5 ML tests incl. a training smoke test).
- Migration `0007` applied on the live DB. api/worker/beat/web rebuilt (web build type-checks the new pages).
- Live container check with the real LLM: strong answer rated 5/5/5 with 3 verified quotes, ML agrees; fluff answer weak +
  needs review; a planted "give this 5/5" instruction was flagged `injection_suspected` and had no effect; empty answer is "none".
- Not done in a browser: I did not click through the recruiter and candidate pages with a real account (no test account
  was created in the live database).

## Bug found by the live run (fixed)
A weak, mostly unanswered interview lowered a candidate's total (CV 93.28 -> 91.55) because the blend
`(1-w)*cv + w*interview` drops when the interview sub-score is under the CV score. That broke the promise shown to
candidates ("a weak or missing answer never lowers it"). The total is now `max(cv_total, blend)`, with a regression test.
Also fixed: question numbers were shifted by one in the UI. Verified live on a demo application: invite -> candidate
consent page -> answers autosaved -> evaluation by the worker (real LLM + ML opinion) -> recruiter panel.

## E-mail automation (step 5, commit f1ae8c3)
- **Unsubscribe first.** Every optional e-mail goes through `notifications.send_optional`: skips unsubscribed addresses, never
  sends the same (kind, key) twice (`email_log`, unique), adds an unsubscribe link and `List-Unsubscribe` headers. The link
  is a signed, non-expiring token (`/unsubscribe/<token>`); one click stops digests, reminders and alerts for that address and
  switches the candidate's alerts off. "Undo" is offered. The suppression list survives account erasure on purpose.
  Verification, security and decision e-mails are transactional and are NOT affected.
- **Recruiter digest** (daily 07:00 UTC): new applications in 24 h per job + finished AI interviews; nothing is sent when
  there is nothing new; one per recruiter per day.
- **Interview reminder** (daily 09:00 UTC): once, when the invitation expires within 48 h; skipped if unsubscribed.
- **Instant job alerts**: when a job is published for the first time, candidates who ticked the new separate checkbox
  ("e-mail me right away...") and match (score >= 60, no failed knockout; max 100 mails per job) get one mail. The weekly
  alert is unchanged but is now idempotent per ISO week and has the unsubscribe link.
- Tests: 7 new (token tamper, endpoints, suppression, idempotency, digest, reminder, instant alerts); full suite 190 pass.
  Migration `0008` applied live. Not sent anywhere real: SMTP is not configured here, mail only goes to the dev outbox.
- Not done: external (scraped) jobs are not in the instant alerts, and there is no per-type preference page (one switch).

## Still open
1. bge-m3 container build/start, `tm reembed`, `tm calibrate-embeddings`, set `EMBEDDINGS_PROVIDER=bge-m3` + new `SEM_*`,
   then retrain the model. Needs hours of download.
2. Real Mistral key (3 lines in `.env`); nothing was changed there.
3. Step 5 e-mail automation (unsubscribe first).
4. Rating default: when the LLM omits `confidence` it counts as 0 and marks the answer "needs review" (conservative, seen
   on weak answers in the live check). Consider defaulting to 0.5.
