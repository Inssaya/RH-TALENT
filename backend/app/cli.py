"""Operations CLI: `tm <command>` (or `python -m app.cli <command>`)."""
import argparse
import json
import random
import sys

from sqlalchemy import select

from .config import get_settings
from .db import session_factory
from .models import now


def bootstrap(_):
    """Create the platform administrator from ADMIN_EMAIL / ADMIN_PASSWORD (idempotent)."""
    from .models import User
    from .security import hash_password
    s = get_settings()
    if not s.admin_email or not s.admin_password:
        print("ADMIN_EMAIL / ADMIN_PASSWORD not set: no administrator created")
        return
    with session_factory()() as db:
        if db.scalar(select(User.id).where(User.email == s.admin_email.lower())):
            print("administrator already exists")
            return
        # The administrator must enrol two-factor authentication at the first login.
        db.add(User(email=s.admin_email.lower(), password_hash=hash_password(s.admin_password),
                    full_name="Platform Admin", role="platform_admin", email_verified_at=now()))
        db.commit()
        print(f"administrator {s.admin_email} created")


def seed_demo(args):
    """Demo base: 10 fictitious companies x 3 jobs = 30 published jobs, with synthetic applications."""
    from . import services
    from .ai.scoring import DEFAULT_WEIGHTS
    from .evaluation import OCCUPATIONS, make_candidate, make_job
    from .models import Applicant, Application, Job, Membership, Organization, User
    from .security import hash_password
    rng = random.Random(42)
    names = ["Atlas Logistique", "Nova Data", "Médina Santé", "Sahara Industries", "Rif Finance", "Oasis Digital",
             "Cèdre Conseil", "Maghreb Auto", "Zellige Tech", "Horizon Retail"]
    sectors = {
        "Atlas Logistique": "logistics", "Nova Data": "tech", "Médina Santé": "healthcare",
        "Sahara Industries": "manufacturing", "Rif Finance": "finance", "Oasis Digital": "tech",
        "Cèdre Conseil": "consulting", "Maghreb Auto": "automotive", "Zellige Tech": "tech",
        "Horizon Retail": "retail",
    }
    occs = list(OCCUPATIONS)
    with session_factory()() as db:
        if db.scalar(select(Organization.id).where(Organization.slug == "atlas-logistique")):
            print("demo data already present")
            return
        idx = 0
        for i, name in enumerate(names):
            user = User(email=f"recruteur{i + 1}@demo.example.org", password_hash=hash_password(args.password),
                        full_name=f"Recruteur {name}", role="recruiter", email_verified_at=now())
            org = Organization(name=name, slug=services.slugify(name), verified=True, city=rng.choice(["Casablanca", "Rabat", "Tanger"]),
                               country="Maroc", description=f"{name} (entreprise fictive de démonstration).",
                               sector=sectors.get(name, ""))
            db.add_all([user, org])
            db.flush()
            db.add(Membership(user_id=user.id, organization_id=org.id, role="org_admin"))
            for k in range(3):
                draft = make_job(rng, occs[(i * 3 + k) % len(occs)], "fr" if (i + k) % 3 else "en")
                clean = {kk: v for kk, v in draft.items() if not kk.startswith("_") and kk != "occupation"}
                clean["country"] = {"Casablanca": "Maroc", "Rabat": "Maroc", "Tanger": "Maroc", "Marrakech": "Maroc",
                                    "Paris": "France", "Lyon": "France", "Tunis": "Tunisie"}.get(clean["city"], "Maroc")
                job = Job(organization_id=org.id, slug=services.unique_slug(db, Job, f"{clean['title']}-{name}"),
                          created_by=user.id, weights=dict(DEFAULT_WEIGHTS), status="published", published_at=services.now())
                db.add(job)
                db.flush()
                services.new_job_version(db, job, clean, user)
                grades = [3, 3, 2, 2, 1, 1, 0, 0][: args.candidates]
                for g in grades:
                    idx += 1
                    c = make_candidate(rng, draft, g, idx)
                    email = c["text"].split("\n")[2].split(" | ")[0]
                    applicant = Applicant(email=email, full_name=c["name"])
                    db.add(applicant)
                    db.flush()
                    doc = services.store_document(db, c["text"].encode(), "cv.txt")
                    app = Application(job_id=job.id, applicant_id=applicant.id, document_id=doc.id, source="public")
                    services.issue_magic_link(app)
                    db.add(app)
                    db.flush()
                    services.process_application(db, app.id)
            db.commit()
            print(f"{name}: 3 jobs")
    print(f"done. Recruiter logins: recruteur1..10@demo.example.org / {args.password}")


def seed_cv_accounts(args):
    """Seed real, logged-in-able candidate accounts from a CV dataset: `<dir>/accounts.csv` (columns include
    email, full_name, file) plus the matching PDF for each row, read from inside this container (copy the
    dataset in first, e.g. `docker cp seed-data/.../cv-dataset pfa5-api-1:/tmp/cv-dataset`). Mirrors
    candidate.upload_cv(): store_document() + parse_stored() + extract_profile(), all in-process, so it
    bypasses the HTTP layer and its /auth/register rate limit entirely -- same pattern as seed_demo/bootstrap.
    Idempotent: an e-mail that already has an account is skipped. All accounts share one fixed test password."""
    import csv
    import os

    from . import services
    from .ai.embeddings import embed
    from .ai.extraction import extract_profile, profile_text
    from .models import CandidateProfile, User
    from .security import hash_password

    csv_path = os.path.join(args.dir, "accounts.csv")
    if not os.path.isfile(csv_path):
        sys.exit(f"no accounts.csv at {csv_path}")
    with open(csv_path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    created = skipped = failed = 0
    with session_factory()() as db:
        for row in rows:
            email = row["email"].strip().lower()
            if db.scalar(select(User.id).where(User.email == email)):
                skipped += 1
                print(f"skip (already exists): {email}")
                continue
            pdf_path = os.path.join(args.dir, row["file"])
            if not os.path.isfile(pdf_path):
                failed += 1
                print(f"FAILED {email}: no such file {pdf_path}")
                continue
            try:
                with open(pdf_path, "rb") as pf:
                    data = pf.read()
                user = User(email=email, password_hash=hash_password(args.password),
                            full_name=row["full_name"].strip() or email, role="candidate", locale="en",
                            email_verified_at=now())
                db.add(user)
                db.flush()
                doc = services.store_document(db, data, row["file"], owner_user_id=user.id)
                services.parse_stored(doc)
                profile_data, degraded = extract_profile(doc.text)
                profile_data["full_name"] = user.full_name
                db.add(CandidateProfile(user_id=user.id, data=profile_data,
                                        embedding=embed(profile_text(profile_data)), document_id=doc.id))
                db.commit()
                created += 1
                print(f"created: {email} ({row.get('speciality', '')}/{row.get('level', '')})"
                     f"{' [degraded extraction]' if degraded else ''}")
            except Exception as exc:  # noqa: BLE001 -- keep seeding the rest of the dataset
                db.rollback()
                failed += 1
                print(f"FAILED {email}: {exc!r}")
    print(f"done. created={created} skipped={skipped} failed={failed} (password: see args.password / --password)")


def reextract_cv_profiles(args):
    """Re-run extract_profile() against the already-stored Document.text of existing CandidateProfile
    rows, and save the refreshed profile + embedding. For fixing already-seeded accounts after an
    extraction.py bug fix, without re-uploading/re-parsing the CV (the parsed text is already in the
    `documents` table) and without touching the account itself. Pass --email-like to limit to a subset
    (SQL LIKE pattern, e.g. '%@example.com')."""
    from .ai.embeddings import embed
    from .ai.extraction import extract_profile, profile_text
    from .models import CandidateProfile, Document, User
    updated = skipped = failed = 0
    with session_factory()() as db:
        q = (select(CandidateProfile, Document, User)
             .join(Document, Document.id == CandidateProfile.document_id)
             .join(User, User.id == CandidateProfile.user_id))
        if args.email_like:
            q = q.where(User.email.like(args.email_like))
        for profile, doc, user in db.execute(q).all():
            if not doc.text:
                skipped += 1
                print(f"skip (no parsed text): {user.email}")
                continue
            try:
                data, degraded = extract_profile(doc.text)
                data["full_name"] = user.full_name
                profile.data, profile.embedding = data, embed(profile_text(data))
                db.commit()
                updated += 1
                print(f"updated: {user.email} title={data.get('title')!r}{' [degraded]' if degraded else ''}")
            except Exception as exc:  # noqa: BLE001 -- keep going through the rest of the batch
                db.rollback()
                failed += 1
                print(f"FAILED {user.email}: {exc!r}")
    print(f"done. updated={updated} skipped={skipped} failed={failed}")


def backfill_sectors(_):
    """One-off backfill: set Organization.sector on existing rows for the 10 seed_demo companies
    (confirmed empty on every seeded org -- seed_demo itself now sets it for any *new* seed, but this
    fixes rows already in a dev DB from before that change, without wiping/reseeding anything else)."""
    from .models import Organization
    sectors = {
        "Atlas Logistique": "logistics", "Nova Data": "tech", "Médina Santé": "healthcare",
        "Sahara Industries": "manufacturing", "Rif Finance": "finance", "Oasis Digital": "tech",
        "Cèdre Conseil": "consulting", "Maghreb Auto": "automotive", "Zellige Tech": "tech",
        "Horizon Retail": "retail",
    }
    updated = 0
    with session_factory()() as db:
        for org in db.scalars(select(Organization).where(Organization.name.in_(sectors))).all():
            if not org.sector:
                org.sector = sectors[org.name]
                updated += 1
        db.commit()
    print(f"done. updated={updated} organization(s)")


def synth(args):
    from .evaluation import generate
    data = generate(args.jobs, args.per_job, args.seed)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    print(f"{args.out}: {len(data['jobs'])} jobs x {args.per_job} candidates")


def eval_(args):
    """Evaluation bench. Exits 1 when the ranking does not beat BM25 by the required margin."""
    from .evaluation import evaluate, load_or_generate
    report = evaluate(load_or_generate(args.data), args.n)
    print(json.dumps(report, indent=2))
    ok = report["gain_vs_bm25"] >= args.min_gain and report["counterfactual_gap_max"] < 0.03
    sys.exit(0 if ok else 1)


def import_esco(args):
    from .ai.skills import import_esco as run
    print(f"{run(args.csv, args.lang)} ESCO skills in the local extension")


def tasks(args):
    """Run a maintenance task now (same code as the scheduler)."""
    from . import matching, services
    fn = {"rejections": services.send_pending_rejections, "retention": services.purge_retention,
          "alerts": matching.send_job_alerts}[args.name]
    with session_factory()() as db:
        print(fn(db))
        db.commit()


def reset_2fa(args):
    """Lost authenticator: remove the second factor. Mandatory roles must enrol again at next login."""
    from .models import User
    with session_factory()() as db:
        u = db.scalar(select(User).where(User.email == args.email.lower()))
        if not u:
            sys.exit(f"no user {args.email}")
        u.totp_enabled, u.totp_secret, u.totp_pending_secret = False, None, None
        db.commit()
    print(f"two-factor authentication reset for {args.email}")


def verify_email(args):
    """Mark an address as verified by hand (pilots without SMTP). Only do this after checking the person's identity."""
    from .models import User
    with session_factory()() as db:
        u = db.scalar(select(User).where(User.email == args.email.lower()))
        if not u:
            sys.exit(f"no user {args.email}")
        u.email_verified_at = u.email_verified_at or now()
        db.commit()
    print(f"{args.email} marked as verified")


def pull_external_jobs(args):
    """Pull job postings from the web for one search query: search_postings() -> extract_job()
    -> save_external_job(), same pipeline the Celery beat task runs on a schedule, run by hand
    while building/debugging (see agents/reports/architect-plan-2026-12-13-external-jobs.md)."""
    import hashlib

    from .ai.external_jobs import extract_job, save_external_job, search_postings
    from .models import ExternalJob
    saved = duplicates = skipped = 0
    with session_factory()() as db:
        for snippet in search_postings(args.query, args.max_results):
            extracted = extract_job(snippet)
            if extracted is None:
                skipped += 1
                continue
            url = (extracted.get("url") or "").strip().lower()
            dedup_key = hashlib.sha256(url.encode()).hexdigest() if url else None
            # Check existence *before* save_external_job (which upserts) so we can tell a
            # fresh insert from a re-affirmed duplicate for the summary line below.
            existed_before = bool(dedup_key and db.scalar(
                select(ExternalJob.id).where(ExternalJob.dedup_key == dedup_key)))
            result = save_external_job(db, extracted)
            if result is None:
                skipped += 1
            elif existed_before:
                duplicates += 1
            else:
                saved += 1
        db.commit()
    print(f"saved {saved} new, {duplicates} duplicates, {skipped} skipped")


def scrape_joblia_cmd(args):
    """Scrape internship/PFE offers from joblia.ma page by page, saving and committing after each page so
    a crash or Ctrl-C keeps what was already collected. Also appends every job to a JSONL file."""
    import json

    from .ai.external_jobs import save_external_job, url_dedup_key
    from .ai.scraping import scrape_joblia
    from .models import ExternalJob
    got = new = dup = 0
    page = args.start_page
    with session_factory()() as db, open(args.out, "a", encoding="utf-8") as fh:
        while got < args.max_jobs and page < args.start_page + args.max_pages:
            out = scrape_joblia(max_pages=1, max_jobs=args.max_jobs - got, start_page=page)
            st = out["stats"]
            for job in out["jobs"]:
                key = url_dedup_key(job["url"])
                existed = bool(db.scalar(select(ExternalJob.id).where(ExternalJob.dedup_key == key)))
                if save_external_job(db, job) is None:
                    continue
                dup += existed
                new += not existed
                got += 1
                fh.write(json.dumps(job, ensure_ascii=False) + "\n")
            db.commit()
            fh.flush()
            print(f"page {page}: {st} | total {got} (new {new}, duplicates {dup})", flush=True)
            if st["urls"] == 0 or st["blocked"]:
                break
            page += 1
    print(f"done: {got} jobs ({new} new, {dup} duplicates), last page {page}")


def scrape_stagiaires_cmd(args):
    """Scrape offers listed in stagiaires.ma's sitemap, newest first, in batches of 25: each batch is saved and
    committed before the next, and every job is appended to a JSONL file."""
    import json

    from .ai.external_jobs import save_external_job, url_dedup_key
    from .ai.scraping import scrape_detail_urls, stagiaires_offer_urls
    from .models import ExternalJob
    urls = stagiaires_offer_urls()[args.offset:]
    print(f"sitemap offers available: {len(urls)} (after offset {args.offset})", flush=True)
    got = new = dup = 0
    with session_factory()() as db, open(args.out, "a", encoding="utf-8") as fh:
        for i in range(0, len(urls), 25):
            if got >= args.max_jobs:
                break
            out = scrape_detail_urls(urls[i:i + 25], delay=args.delay)
            for job in out["jobs"]:
                if got >= args.max_jobs:
                    break
                existed = bool(db.scalar(select(ExternalJob.id).where(ExternalJob.dedup_key == url_dedup_key(job["url"]))))
                if save_external_job(db, job) is None:
                    continue
                dup += existed
                new += not existed
                got += 1
                fh.write(json.dumps(job, ensure_ascii=False) + "\n")
            db.commit()
            fh.flush()
            print(f"batch {i // 25 + 1}: {out['stats']} | total {got} (new {new}, duplicates {dup})", flush=True)
            if out["stats"]["blocked"] >= 10:
                print("too many blocked requests, stopping")
                break
    print(f"done: {got} jobs ({new} new, {dup} duplicates)")


def reembed(args):
    """Recompute every stored embedding with the CURRENT provider (run after changing EMBEDDINGS_PROVIDER).
    Vectors from two providers must never share a column, so this walks all four tables."""
    from .ai.embeddings import embed_many
    from .ai.extraction import profile_text
    from .ai.scoring import job_text
    from .config import get_settings
    from .models import Application, CandidateProfile, ExternalJob, JobVersion
    print(f"provider: {get_settings().embeddings_provider} (service: {get_settings().embed_url or 'in-process'})", flush=True)
    tables = {
        "job_versions": (JobVersion, lambda r: job_text(r.draft or {})),
        "candidate_profiles": (CandidateProfile, lambda r: profile_text(r.data or {})),
        "applications": (Application, lambda r: profile_text(r.profile) if r.profile else ""),
        "external_jobs": (ExternalJob, lambda r: f"{r.title} {r.description} {' '.join(str(s) for s in r.skills or [])}"),
    }
    for name, (model, text_of) in tables.items():
        if args.only and name not in args.only:
            continue
        done = skipped = 0
        with session_factory()() as db:
            ids = list(db.scalars(select(model.id)))
            for i in range(0, len(ids), 32):
                rows = [db.get(model, rid) for rid in ids[i:i + 32]]
                work = [(r, text_of(r)) for r in rows]
                skipped += sum(1 for _, t in work if not t.strip())
                work = [(r, t) for r, t in work if t.strip()]
                for (r, _), vec in zip(work, embed_many([t for _, t in work]), strict=True):
                    r.embedding = vec
                done += len(work)
                db.commit()
                print(f"{name}: {done}/{len(ids)}", end="\r", flush=True)
        print(f"{name}: {done} re-embedded, {skipped} without text left unchanged")


def calibrate_embeddings(args):
    """Measure how well hash vs the current provider (bge-m3) separate relevant from irrelevant CV<->job pairs and
    print the recommended SEM_LOW / SEM_HIGH / EXP_RELEVANCE_COS. Labels are proxy labels (same occupation family
    = relevant) unless `--pairs rated.csv` (columns profile_id, job_ref, rating) is given. See ai/calibration.py."""
    import csv
    import random

    from .ai.calibration import occupation_family, summarize, youden_threshold
    from .ai.embeddings import _hash_embed, cosine, embed_many
    from .ai.extraction import profile_text
    from .ai.scoring import job_text
    from .config import get_settings
    from .models import CandidateProfile, ExternalJob, Job, JobVersion
    s = get_settings()
    rnd = random.Random(7)
    with session_factory()() as db:
        profiles = [(str(p.id), p.data or {}) for p in db.scalars(select(CandidateProfile))]
        jobs = [(f"job:{v.job_id}", v.draft.get("title", ""), job_text(v.draft)) for v in db.scalars(
            select(JobVersion).join(Job, (Job.id == JobVersion.job_id) & (JobVersion.number == Job.current_version))
            .where(Job.status == "published"))]
        jobs += [(f"ext:{e.id}", e.title, f"{e.title} {e.description} {' '.join(str(x) for x in e.skills or [])}")
                 for e in db.scalars(select(ExternalJob).where(ExternalJob.status == "active").limit(400))]
    prof = {pid: (d.get("title", ""), profile_text(d), d) for pid, d in profiles}
    job = {ref: (title, text) for ref, title, text in jobs}

    pairs: list[tuple[str, str, int]] = []  # (profile_id, job_ref, relevant 0/1)
    if args.pairs:
        with open(args.pairs, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["rating"].strip() and r["profile_id"] in prof and r["job_ref"] in job:
                    pairs.append((r["profile_id"], r["job_ref"], int(int(r["rating"]) >= 1)))
        kind = f"human ratings ({len(pairs)} pairs from {args.pairs})"
    else:
        pos, neg = [], []
        for pid, (title, _, _) in prof.items():
            fam = occupation_family(title)
            if not fam:
                continue
            for ref, (jt, _) in job.items():
                jf = occupation_family(jt)
                if jf:
                    (pos if jf == fam else neg).append((pid, ref, int(jf == fam)))
        rnd.shuffle(pos), rnd.shuffle(neg)
        pairs = pos[:args.max_pairs] + neg[:args.max_pairs]
        kind = f"PROXY labels (same occupation family from titles); {len(pos)} relevant / {len(neg)} irrelevant pairs available"
    if args.export_for_rating:
        sample = rnd.sample(pairs, min(60, len(pairs)))
        with open(args.export_for_rating, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["profile_id", "job_ref", "cv_title", "job_title", "rating"])
            for pid, ref, _ in sample:
                w.writerow([pid, ref, prof[pid][0], job[ref][0], ""])
        print(f"wrote {len(sample)} pairs to rate (rating: 0 = not relevant, 1 = relevant, 2 = strongly relevant): {args.export_for_rating}")
    print(f"labels: {kind}")

    texts = sorted({prof[p][1] for p, _, _ in pairs} | {job[r][1] for _, r, _ in pairs})
    index = {t: i for i, t in enumerate(texts)}
    vecs = {"hash": [_hash_embed(t, s.embedding_dim) for t in texts]}
    if s.embeddings_provider == "bge-m3":
        print(f"embedding {len(texts)} texts with bge-m3 ...", flush=True)
        vecs["bge-m3"] = embed_many(texts)
    report = {"labels": kind, "providers": {}}
    for name, v in vecs.items():
        cos = [(cosine(v[index[prof[p][1]]], v[index[job[r][1]]]), lab) for p, r, lab in pairs]
        res = summarize([c for c, lab in cos if lab], [c for c, lab in cos if not lab])
        # experience-level threshold: one CV experience vs a job, relevant when their occupation families match
        pos_e, neg_e = [], []
        for pid, (_, _, d) in prof.items():
            for e in (d.get("experiences") or [])[:4]:
                fam = occupation_family(e.get("title", ""))
                blob = f"{e.get('title', '')} {e.get('description', '')}"
                if not fam or not blob.strip():
                    continue
                for ref in rnd.sample(list(job), min(8, len(job))):
                    jf = occupation_family(job[ref][0])
                    if jf:
                        (pos_e if jf == fam else neg_e).append((blob, job[ref][1]))
        pos_e, neg_e = pos_e[:150], neg_e[:150]
        if pos_e and neg_e:
            ev = {"hash": lambda t: _hash_embed(t, s.embedding_dim), "bge-m3": lambda t: embed_many([t])[0]}[name]
            cache: dict[str, list[float]] = {}
            def emb(t, f=ev, c=cache):
                return c.setdefault(t, f(t))
            res["exp_relevance_cos"] = round(youden_threshold([cosine(emb(a), emb(b)) for a, b in pos_e],
                                                              [cosine(emb(a), emb(b)) for a, b in neg_e]), 3)
        report["providers"][name] = res
        print(f"\n[{name}] {res}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
    best = report["providers"].get("bge-m3")
    if best:
        print("\nPut in .env for bge-m3:\n"
              f"SEM_LOW={best['sem_low']}\nSEM_HIGH={best['sem_high']}\n"
              f"EXP_RELEVANCE_COS={best.get('exp_relevance_cos', s.exp_relevance_cos)}")


def scrape_run_cmd(args):
    """Run the same daily crawl the scheduler runs, now, for one site or all of them."""
    from .ai.scrape_runner import SITES, run_site
    for site in (SITES if args.site == "all" else [args.site]):
        with session_factory()() as db:
            run = run_site(db, site, max_new=args.max_new)
            print(f"{site}: {run.status} {run.stats} {run.note}", flush=True)


def train_answer_model(args):
    """Train the answer-quality model offline on a synthetic EN+FR dataset and save it (versioned JSON)."""
    from .ml.train import run
    m = run(candidates=args.candidates, seed=args.seed, version=args.version, llm_sample=args.llm_sample)
    both = m["metrics"]["slices"]["test_both"]["model"]
    print(f"\n{m['version']}: strict test (new candidates AND new question families) n={both['n']} "
          f"accuracy={both['accuracy']} CI95={both['accuracy_ci95']} macro-F1={both['macro_f1']}")
    print("confusion (rows=true weak/partial/strong, cols=predicted):", both["confusion"])
    print("caveat:", m["caveat"])


def eval_answer_model(args):
    """Measure the model and the AI rubric against recruiter ratings collected from real interviews."""
    from .ml.evaluate import feedback_metrics
    with session_factory()() as db:
        print(json.dumps(feedback_metrics(db), indent=2, ensure_ascii=False))


def audit_verify(_):
    from .audit import verify_chain
    with session_factory()() as db:
        out = verify_chain(db)
    print(out)
    sys.exit(0 if out["ok"] else 1)


def main():
    p = argparse.ArgumentParser(prog="tm")
    sub = p.add_subparsers(required=True)
    sub.add_parser("bootstrap").set_defaults(fn=bootstrap)
    s = sub.add_parser("seed-demo")
    s.add_argument("--password", default="demo-password-2026")
    s.add_argument("--candidates", type=int, default=6)
    s.set_defaults(fn=seed_demo)
    s = sub.add_parser("seed-cv-accounts")
    s.add_argument("--dir", default="/tmp/cv-dataset", help="Directory holding accounts.csv and the CV PDFs")
    s.add_argument("--password", default="CvDataset-2026!", help="Shared test password for all seeded accounts")
    s.set_defaults(fn=seed_cv_accounts)
    sub.add_parser("backfill-sectors").set_defaults(fn=backfill_sectors)
    s = sub.add_parser("reextract-cv-profiles")
    s.add_argument("--email-like", default=None, help="SQL LIKE pattern to limit which accounts get re-extracted")
    s.set_defaults(fn=reextract_cv_profiles)
    s = sub.add_parser("synth")
    s.add_argument("--out", default="synth.json")
    s.add_argument("--jobs", type=int, default=20)
    s.add_argument("--per-job", type=int, default=15)
    s.add_argument("--seed", type=int, default=7)
    s.set_defaults(fn=synth)
    s = sub.add_parser("eval")
    s.add_argument("--data")
    s.add_argument("--n", type=int, default=5)
    s.add_argument("--min-gain", type=float, default=0.05)
    s.set_defaults(fn=eval_)
    s = sub.add_parser("import-esco")
    s.add_argument("csv")
    s.add_argument("--lang", default="en")
    s.set_defaults(fn=import_esco)
    s = sub.add_parser("task")
    s.add_argument("name", choices=["rejections", "retention", "alerts"])
    s.set_defaults(fn=tasks)
    sub.add_parser("audit-verify").set_defaults(fn=audit_verify)
    s = sub.add_parser("pull-external-jobs")
    s.add_argument("--query", required=True)
    s.add_argument("--max-results", type=int, default=5)
    s.set_defaults(fn=pull_external_jobs)
    s = sub.add_parser("scrape-joblia")
    s.add_argument("--max-jobs", type=int, default=300)
    s.add_argument("--max-pages", type=int, default=60)
    s.add_argument("--start-page", type=int, default=1)
    s.add_argument("--out", default="/tmp/joblia_jobs.jsonl")
    s.set_defaults(fn=scrape_joblia_cmd)
    s = sub.add_parser("scrape-stagiaires")
    s.add_argument("--max-jobs", type=int, default=300)
    s.add_argument("--offset", type=int, default=0)
    s.add_argument("--delay", type=float, default=2.0)
    s.add_argument("--out", default="/tmp/stagiaires_jobs.jsonl")
    s.set_defaults(fn=scrape_stagiaires_cmd)
    s = sub.add_parser("reembed")
    s.add_argument("--only", nargs="*", choices=["job_versions", "candidate_profiles", "applications", "external_jobs"])
    s.set_defaults(fn=reembed)
    s = sub.add_parser("calibrate-embeddings")
    s.add_argument("--pairs", help="CSV rated by a person: profile_id, job_ref, rating (0/1/2)")
    s.add_argument("--max-pairs", type=int, default=400)
    s.add_argument("--export-for-rating", help="write 60 random pairs to this CSV for you/Mehdi to rate")
    s.add_argument("--out", help="write the report as JSON")
    s.set_defaults(fn=calibrate_embeddings)
    s = sub.add_parser("scrape-run")
    s.add_argument("--site", choices=["joblia", "stagiaires", "all"], default="all")
    s.add_argument("--max-new", type=int, default=None)
    s.set_defaults(fn=scrape_run_cmd)
    s = sub.add_parser("train-answer-model")
    s.add_argument("--candidates", type=int, default=1000)
    s.add_argument("--seed", type=int, default=7)
    s.add_argument("--version", default="answer_quality_v1")
    s.add_argument("--llm-sample", type=int, default=0, help="also rate this many held-out answers with the product's LLM rubric")
    s.set_defaults(fn=train_answer_model)
    sub.add_parser("eval-answer-model").set_defaults(fn=eval_answer_model)
    for name, fn in (("reset-2fa", reset_2fa), ("verify-email", verify_email)):
        s = sub.add_parser(name)
        s.add_argument("email")
        s.set_defaults(fn=fn)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
