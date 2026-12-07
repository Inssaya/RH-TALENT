# TalentMatch – Front-end audit + improvement plan (seed memory for the Tester agent)

> This is the original human-provided audit, done before demo data existed (jobs lists were empty
> everywhere). Treat it as your starting case file, not current truth — re-verify every finding against
> the live site now that `seed-demo` has run (30 real jobs, candidates, recruiter accounts exist). See
> `agents/reports/session-context.md` for what else changed since this was written.

Audited: 29 Nov 2026, `http://localhost/` (Next.js app router, FR/EN/AR).
Method: opened every public route in Chrome and read the accessibility tree and page text; switched language to Arabic; tested a 404.

**Not covered (be aware):** the recruiter dashboard, candidate profile, job detail page, apply flow and shortlist screens. They need an account and at least one published job, and I did not create an account for you. The homepage search *submit* behaviour (which URL it goes to) was not verified because the test script failed. Section 6 lists what to re-test once seed data exists.

Reference sites studied: Jobzyn (Maroc), Stagiaires.ma, We Work Remotely.

---

## 1. Route map (what exists)

| Route | Purpose | State |
|---|---|---|
| `/` | Home: hero + search, 3 value cards, latest jobs | Works, jobs list empty |
| `/jobs` | Job search with 4 filters | Works, "0 offre(s)" |
| `/how-ai-works` | AI transparency page | Strong content, plain text |
| `/login`, `/register`, `/forgot` | Auth | Present |
| `/track` | Recover application tracking link | Present |
| `/help` | Static FAQ | Present |
| `/legal/privacy` | Privacy notice | Present |
| any other | 404 (FR + EN + AR in one line) | Works |

---

## 2. Button-by-button / section-by-section report

### 2.1 Global header (all pages)
| Element | Behaviour found | Problem | Severity |
|---|---|---|---|
| Logo "TalentMatch" | Link to `/` | OK. Only text, no icon or favicon (no `<link rel=icon>` found) | Low |
| "Offres" | → `/jobs` | OK. Link is only 20 px tall (touch target < 44 px) | Low |
| "Comment fonctionne l'IA" | → `/how-ai-works` | Takes prime nav space; fine for trust, but a candidate-facing nav lacks "Entreprises", "Conseils" | Low |
| Language select (FR/EN/AR) | Switches UI; AR flips to RTL | **Content stays French in Arabic**: hero title, subtitle, search placeholders, card text and footer were not translated, only header and some labels. Mixed FR text inside RTL layout also puts punctuation on the wrong side ("décision." shows with the dot at the left) | High |
| "Se connecter" | → `/login` | **Missing on `/jobs`**: the header there shows no login / publish buttons, unlike the other pages | Medium |
| "Publier une offre" | → `/register?role=recruiter` | Good CTA, but the same button is shown to job seekers and recruiters equally | Low |

### 2.2 Home `/`
**Hero**
- Title "Recrutez plus vite. Expliquez chaque décision." and subtitle speak only to **recruiters**, while the search box under them is a **job-seeker** tool. Two audiences, one message. Candidates get no direct "Postuler / Créer mon profil" CTA.
- Search form: two fields ("Intitulé, compétence ou entreprise", "Ville") plus "Rechercher". Works visually. No autocomplete, no city suggestions, no quick chips.
- Empty "Ville" field is narrow compared with the keyword field. Button is white-on-blue and looks secondary.

**Three value cards** ("Publiez en 5 minutes", "Une shortlist que vous contrôlez", "Conforme par conception")
- Static text, not clickable. Good copy, but no link to the matching page (`/how-ai-works`, `/register?role=recruiter`).
- Recruiter-only. Nothing for candidates (CV analysis, transparent scoring, no ghosting).

**"Dernières offres"**
- Shows "Aucune offre n'est publiée pour le moment." The page looks dead on first visit. No illustration, no CTA like "Publier la première offre".
- "Voir toutes les offres →" → `/jobs`. OK.

**Footer**: "© TalentMatch", "Comment fonctionne l'IA", "Confidentialité et vos droits", "Aide", "J'ai perdu mon lien de suivi". All work. No Contact, no Conditions d'utilisation page (the register checkbox mentions "conditions d'utilisation" but links only to privacy), no social links, no language list.

### 2.3 Jobs `/jobs`
| Element | Finding |
|---|---|
| "Mots-clés", "Ville" | Plain text inputs, no suggestions |
| "Mode de travail" select | Tous / Sur site / Hybride / Télétravail. Good |
| "Contrat" select | Tous / CDI / CDD / Stage / Alternance / Freelance. Good. Missing **PFE** and **Premier emploi** (both are major categories on Stagiaires.ma) |
| "Rechercher" | Submit button. No live filtering, no URL state confirmed |
| "0 offre(s)" | Awkward "(s)" plural, no empty state, no "créer une alerte" |
| Missing | Sorting, date posted, experience level, salary, sector, pagination, save job, job cards (could not check, no data) |

### 2.4 `/how-ai-works`
- Excellent trust content: what is automated, how CVs are read, scoring weights, fairness guard-rails, limits, rights.
- Wall of text: no table of contents, no icons, no weighting chart, no example score card. Long lines.
- No CTA at the bottom ("Publier une offre" / "Voir les offres").

### 2.5 Login `/login`
- Fields: E-mail, Mot de passe. Buttons/links: "Se connecter", "Mot de passe oublié ?", "Créer un compte", "J'ai perdu mon lien de suivi".
- No show/hide password toggle detected, no social login (Google/LinkedIn), no "Rester connecté", no role hint (candidate vs recruiter).
- Good: `/track` link for guest applicants.

### 2.6 Register `/register`
- Tabs "Je cherche un emploi" / "Je recrute"; recruiter tab adds "Nom de l'entreprise". Good pattern.
- "Mot de passe (10 caractères minimum)": rule is stated but there is no strength meter or live validation.
- Checkbox: text mentions "conditions d'utilisation" but the only link goes to the privacy page (legal gap).
- Candidate tab asks for almost nothing; no CV upload at sign-up (the help page says you upload the CV once after).
- "Créer mon compte", "J'ai déjà un compte": work.

### 2.7 Forgot `/forgot` and Track `/track`
- Forgot: one e-mail field + "Envoyer le lien". Minimal, fine. No confirmation state could be checked.
- Track: clear explanation and "M'envoyer mes liens". Good privacy wording.

### 2.8 Help `/help`, Privacy `/legal/privacy`
- Content is clear and honest. Pure text: no search, no accordion for the FAQ, no contact form, no anchor menu.
- Page `<title>` on privacy is **English** ("Privacy and your rights · TalentMatch") while UI is French; other pages use a generic "TalentMatch". Poor SEO and tab titles.

### 2.9 404
- Trilingual one-liner. No "Retour à l'accueil" button, no search.

### 2.10 Cross-cutting
- No favicon / no social preview (`og:`) tags; one meta description only (English).
- No images at all on any page: the site feels bare, no company logos.
- No cookie banner (fine if no tracking, but confirm).
- Accessibility positives: skip-link "Aller au contenu", labels on every field, semantic landmarks. Negatives: small link targets, RTL mixing, colour contrast of the white button on gradient should be checked.
- No console errors were captured on load.

---

## 3. What the three reference sites do better

**Jobzyn (jobzyn.com/fr/jobs/maroc)**
- Natural-language **AI search box**: "Décrivez le poste idéal, ex. Chef de produit à Casablanca", plus a **"Recherche par CV"** mode and a "Filtres" drawer.
- **Category chips**: Tech, Finance, RH, Marketing, Commercial, Ingénierie, Consulting, Immobilier.
- Rich **job cards**: company, title, city, contract, on-site/remote, years of experience, "AI Powered" badge, "Voir plus".
- Nav with Emplois / Entreprises / Centre Carrière; FR/EN toggle.

**Stagiaires.ma (stage-emploi-maroc)**
- Focus on **stage / PFE / premier emploi**: contract filter built for students.
- Simple two filters (Lieu, Type de contrat) and a long, scannable list: company, city, type, mode, **"il y a 16 heures"**, "Voir".
- Real pagination (85 pages), lots of "Stagiaire PFE …" titles.

**We Work Remotely**
- **Category blocks** with "Latest post about 5 hours ago" and "View all 133 Customer Support jobs".
- Badges: NEW, Featured, Top 100, Boosted; region flags, salary range, contract.
- Strong freshness and trust signals.

---

## 4. Improvements (prioritised) — for reference; the Architect owns the real plan now

### P0 – Make the product look alive (1 session)
1. Seed script with 30–40 realistic Moroccan jobs. **DONE this session** via `app.cli seed-demo` (10 companies × 3 jobs).
2. Real job cards on `/` and `/jobs`: company initial-logo, title, city, contract badge, mode badge, relative date, skills chips, "Voir l'offre".
3. Fix empty states + pluralization ("0 offre(s)" → proper ICU plural + CTA).

### P1 – Search & filters (Jobzyn + Stagiaires.ma)
4. Homepage hero with two entry paths (seeker search / recruiter publish).
5. Category chips under search.
6. Add PFE and Premier emploi to contract list; add experience level, date posted, sector.
7. Filters in a drawer on mobile, sticky sidebar on desktop, URL-synced.
8. Sort + pagination/infinite scroll.
9. City autocomplete (Moroccan cities).
10. Optional: natural-language search / "search by CV" (reuse existing CV parser).

### P1 – Trust & conversion
11. Per-category blocks with freshness signals.
12. Badges (NEW, Vedette, "Réponse garantie").
13. Candidate CTA + value block in hero.
14. `/how-ai-works`: TOC, weighting chart, example score card, closing CTA.

### P2 – Auth & forms
15. Password show/hide, strength meter, live validation, `autocomplete` attributes.
16. Real Terms page; optional CV upload at candidate registration.
17. Social sign-in if backend supports it.

### P2 – i18n, RTL, SEO, a11y — **ON HOLD: English-only for now, do not implement French/Arabic fixes**
18–19. Translation completeness, RTL logical properties, favicon/og/sitemap/JSON-LD — all deferred.
20. Touch targets ≥ 44px, contrast, focus rings — still relevant in English.
21. 404 page: "Back to home" + search.
22. Header consistency on `/jobs`; mobile hamburger menu.
23. Help page: accordion FAQ, search, contact form.

### P3 – Growth features
24. Job alerts, save job.
25. Company pages.
26. Career blog / CV advice.
27. Share buttons, one-click apply for logged-in candidates.

---

## 5. Ready-to-paste prompts (original, for reference — the Architect will issue its own)

**Prompt A – Seed + job cards**
> Read the repo, then: (1) create a seed script that inserts 40 realistic Moroccan job offers (fake companies, mixed cities, contract types incl. stage/PFE, work modes, skills, posted dates over the last 10 days). (2) Build a reusable `JobCard` component (company initial logo, title, city, contract + mode badges, relative date in FR/EN/AR, skill chips) and use it on `/` and `/jobs`. (3) Replace "0 offre(s)" with ICU plural messages and add a proper empty state. Do not change the API contracts. Run lint and tests.

**Prompt B – Search & filters**
> On `/jobs`, add: category chips, contract options PFE and Premier emploi, experience level, date posted, sort, pagination, city autocomplete (static list of Moroccan cities), and URL-synced filters. Use a drawer on mobile. Make the homepage search navigate with the same query params. Add tests for param parsing.

**Prompt C – Home redesign**
> Redesign the homepage hero with two audience paths (job seeker search + recruiter CTA), category blocks with "latest posted X ago" and "View all N jobs", a candidate value section, and keep the existing recruiter cards below. Keep the visual identity (blue gradient). Mobile first.

**Prompt D – i18n / RTL / SEO** — ON HOLD, do not run yet.

**Prompt E – Auth polish**
> Improve login/register/forgot: password visibility toggle, strength meter, inline validation, correct `autocomplete`, a real Terms page linked from the consent checkbox, and consistent header buttons on every route including `/jobs`.

---

## 6. Re-test list once seed data exists — **seed data now exists, do all of this**
- Homepage search submit → does it land on `/jobs` with the query?
- Job detail page, "Postuler" flow (guest + account), tracking link e-mail.
- Recruiter dashboard: "Nouvelle offre", the assistant (chat / voice / paste / file / form), "Vérifier la qualité et les biais", shortlist rule (top N / score threshold), candidate detail, refuse-with-reason, 10-minute delay.
- Mobile layout (< 400 px) and header menu.
- Keyboard navigation and screen-reader pass.
- Lighthouse (performance, SEO, accessibility).

---

Sources: jobzyn.com/fr/jobs/maroc, stagiaires.ma/stage-emploi-maroc, weworkremotely.com/remote-jobs/for-job-seekers (observed 29 Nov 2026).
