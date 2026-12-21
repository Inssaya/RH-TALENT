"""Background work. One worker process built from the same image as the API (Celery + Redis).
With TASKS_EAGER=true tasks run inline, which is what tests and single-process setups use."""
from celery import Celery
from celery.schedules import crontab

from .config import get_settings
from .db import session_factory

settings = get_settings()
celery = Celery("talentmatch", broker=settings.redis_url, backend=settings.redis_url)
celery.conf.update(
    task_always_eager=settings.tasks_eager, task_acks_late=True, worker_prefetch_multiplier=1,
    task_default_queue="scoring", timezone="UTC", broker_connection_retry_on_startup=True,
    task_routes={"app.tasks.alerts": {"queue": "low"}, "app.tasks.rescore": {"queue": "low"},
                 "app.tasks.stale_application_nudges": {"queue": "low"},
                 "app.tasks.recruiter_digest": {"queue": "low"}, "app.tasks.interview_reminders": {"queue": "low"},
                 "app.tasks.instant_alerts": {"queue": "low"},
                 "app.tasks.pull_external_jobs": {"queue": "low"},
                 "app.tasks.scrape_site": {"queue": "low"}},
    beat_schedule={
        "pending-rejections": {"task": "app.tasks.pending_rejections", "schedule": 60.0},
        "abandoned-interviews": {"task": "app.tasks.abandoned_interviews", "schedule": 60.0},
        "retention-purge": {"task": "app.tasks.retention", "schedule": crontab(hour=3, minute=17)},
        "job-alerts": {"task": "app.tasks.alerts", "schedule": crontab(day_of_week=1, hour=7, minute=40)},
        "stale-application-nudges": {"task": "app.tasks.stale_application_nudges",
                                     "schedule": crontab(hour=8, minute=0)},
        "recruiter-digest": {"task": "app.tasks.recruiter_digest", "schedule": crontab(hour=7, minute=0)},
        "interview-reminders": {"task": "app.tasks.interview_reminders", "schedule": crontab(hour=9, minute=0)},
        "pull-external-jobs": {"task": "app.tasks.pull_external_jobs", "schedule": crontab(hour=4, minute=0)},
        # One task per site, spread out so the two crawls never overlap. Each run is capped by
        # scrape_max_new_per_run / scrape_time_budget_s and by the hard time_limit below.
        "scrape-joblia": {"task": "app.tasks.scrape_site", "schedule": crontab(hour=4, minute=30), "args": ("joblia",)},
        "scrape-stagiaires": {"task": "app.tasks.scrape_site", "schedule": crontab(hour=5, minute=15), "args": ("stagiaires",)},
    },
)

# Small fixed list of search queries covering this platform's actual domain (Morocco-based
# tech/business roles, same occupations/cities evaluation.OCCUPATIONS and seed_demo already use)
# -- not a dynamic per-category system yet, see the architect's plan, step 6.
EXTERNAL_JOB_QUERIES = [
    "data scientist job Casablanca",
    "data engineer job Morocco",
    "back-end developer job Casablanca",
    "front-end developer job Rabat",
    "accountant job Casablanca",
    "financial analyst job Morocco",
    "maintenance technician job Tanger",
    "quality technician job Morocco",
    "logistics coordinator job Morocco",
    "B2B sales representative job Rabat",
    "digital marketing specialist job Casablanca",
    "recruitment officer job Morocco",
    "nurse job Casablanca",
]

# Phase 2 scrapes these directly (or will) -- excluded here so the two pipelines cover
# different ground instead of both finding and saving the same postings.
SCRAPE_TARGET_DOMAINS = ["rekrute.com", "emploi.ma", "anapec.org", "marocannonces.com", "mjobs.ma"]


def _run(fn, *args):
    with session_factory()() as db:
        try:
            out = fn(db, *args)
            db.commit()
            return out
        except Exception:
            db.rollback()
            raise


@celery.task(name="app.tasks.process", autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def process(application_id: str):
    from .services import process_application
    _run(process_application, application_id)


@celery.task(name="app.tasks.rescore")
def rescore(job_id: str):
    from .services import rescore_job
    return _run(rescore_job, job_id)


@celery.task(name="app.tasks.pending_rejections")
def pending_rejections():
    from .services import send_pending_rejections
    return _run(send_pending_rejections)


@celery.task(name="app.tasks.retention")
def retention():
    from .services import purge_retention
    return _run(purge_retention)


@celery.task(name="app.tasks.alerts")
def alerts():
    from .matching import send_job_alerts
    return _run(send_job_alerts)


@celery.task(name="app.tasks.recruiter_digest")
def recruiter_digest():
    from .notifications import send_recruiter_digests
    return _run(send_recruiter_digests)


@celery.task(name="app.tasks.interview_reminders")
def interview_reminders():
    from .notifications import send_interview_reminders
    return _run(send_interview_reminders)


@celery.task(name="app.tasks.instant_alerts", autoretry_for=(Exception,), retry_backoff=True, max_retries=2)
def instant_alerts(job_id: str):
    import uuid

    from .notifications import send_instant_job_alerts
    return _run(send_instant_job_alerts, uuid.UUID(job_id))


@celery.task(name="app.tasks.stale_application_nudges")
def stale_application_nudges():
    from .services import send_stale_application_nudges
    return _run(send_stale_application_nudges)


def _pull_external_jobs(db) -> dict:
    """Same search -> extract -> save pipeline as `tm pull-external-jobs`, run here over the
    whole EXTERNAL_JOB_QUERIES batch. Each query gets its own try/except so one bad query
    (a provider hiccup, an unexpected LLM failure) never aborts the rest of the batch."""
    from .ai.external_jobs import extract_job, save_external_job, search_postings
    saved = failed = 0
    for query in EXTERNAL_JOB_QUERIES:
        try:
            for snippet in search_postings(query, max_results=5, exclude_domains=SCRAPE_TARGET_DOMAINS):
                extracted = extract_job(snippet)
                if extracted is None:
                    continue
                if save_external_job(db, extracted) is not None:
                    saved += 1
        except Exception:  # noqa: BLE001 -- keep going through the rest of the query list
            failed += 1
    return {"queries": len(EXTERNAL_JOB_QUERIES), "saved_or_refreshed": saved, "failed_queries": failed}


@celery.task(name="app.tasks.pull_external_jobs")
def pull_external_jobs():
    return _run(_pull_external_jobs)


@celery.task(name="app.tasks.evaluate_interview", autoretry_for=(Exception,), retry_backoff=True, max_retries=2)
def evaluate_interview(interview_id: str):
    from .interview_service import evaluate_interview as run
    return _run(run, interview_id)


@celery.task(name="app.tasks.abandoned_interviews")
def abandoned_interviews():
    """End interviews whose page stopped sending heartbeats (the candidate left), then rate them."""
    def body(db):
        from sqlalchemy import select
        from . import interview_service as svc
        from .models import Interview
        ended = []
        for iv in db.scalars(select(Interview).where(Interview.status == "started")).all():
            if svc.left(iv) and svc.finish(db, iv, "left"):
                ended.append(str(iv.id))
        db.commit()
        for i in ended:
            enqueue(evaluate_interview, i)
        return len(ended)
    return _run(body)


@celery.task(name="app.tasks.scrape_site", soft_time_limit=2400, time_limit=2700)
def scrape_site(site: str):
    """Daily crawl of one job site. Hard limit 45 min, well under Redis' 1 h redelivery window (acks_late)."""
    from .ai.scrape_runner import run_site

    def go(db):
        run = run_site(db, site)
        return {"site": site, "status": run.status, "stats": run.stats}
    return _run(go)


def enqueue(task, *args) -> None:
    """Queue a task; if the broker is unreachable, run it inline rather than lose the work."""
    try:
        task.delay(*args)
    except Exception:
        task.apply(args=args)
