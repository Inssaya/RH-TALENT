"""Daily crawl of the job sites we are allowed to read (joblia.ma, stagiaires.ma).

One run per site per day, in four cheap steps:
1. discover  the offer URLs the site lists today (listing pages / published sitemaps);
2. refresh   offers we already have: one bulk UPDATE (last_seen_at), no page fetch;
3. fetch     only NEW offers, newest first, at most `scrape_max_new_per_run` (the volume dial), politely;
4. record    a ScrapeRun row (what was found, how many pages had no JSON-LD or were blocked) so a layout change
             shows up in the admin panel instead of silently producing nothing; then expire stale offers.
No LLM is used anywhere: the sites publish schema.org JobPosting JSON-LD.
"""
import logging
import time
from datetime import timedelta
from collections.abc import Callable

import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import ExternalJob, ScrapeRun, now
from . import scraping
from .external_jobs import expire_stale_external_jobs, save_external_job, save_skipped, url_dedup_key

log = logging.getLogger("tm.scrape")
SITES = ("joblia", "stagiaires")
BATCH = 25


def discover_joblia(client: httpx.Client | None, delay: float, max_pages: int = 40) -> tuple[list[str], dict]:
    """All offer URLs on the internship listing, page by page, until a page is empty, blocked or only repeats."""
    seen: dict[str, None] = {}
    stats = {"pages": 0, "blocked_pages": 0}
    for page in range(1, max_pages + 1):
        html = scraping.fetch_html(scraping.joblia_listing_url(page), client=client, delay=delay)
        if html is None:
            stats["blocked_pages"] += 1
            break
        stats["pages"] += 1
        urls = scraping.list_job_urls_joblia(html)
        fresh = [u for u in urls if u not in seen]
        if not fresh:  # empty page, or the site repeats earlier pages
            break
        seen.update(dict.fromkeys(fresh))
    return list(seen), stats


def discover_stagiaires(client: httpx.Client | None, delay: float) -> tuple[list[str], dict]:
    urls = scraping.stagiaires_offer_urls(client=client, delay=delay)
    return urls, {"sitemaps": len(scraping.STAGIAIRES_SITEMAPS)}


DISCOVER: dict[str, Callable] = {"joblia": discover_joblia, "stagiaires": discover_stagiaires}


def _status(stats: dict) -> tuple[str, str]:
    """ok / warn / failed from the run's numbers. Zero URLs = blocked or the layout changed."""
    if stats["urls_found"] == 0:
        return "failed", "No offer URLs found: the site blocked us, is down, or its layout changed."
    fetched = stats["parsed"] + stats["no_jsonld"] + stats["blocked"] + stats["closed"]
    if fetched >= 5:
        bad = (stats["no_jsonld"] + stats["blocked"]) / fetched
        if bad > 0.2:
            return "warn", f"{round(100 * bad)}% of detail pages had no JobPosting data or were blocked: check the site layout."
    return "ok", ""


def run_site(db: Session, site: str, *, client: httpx.Client | None = None, max_new: int | None = None,
             delay: float | None = None, time_budget_s: int | None = None) -> ScrapeRun:
    s = get_settings()
    max_new = s.scrape_max_new_per_run if max_new is None else max_new
    delay = s.scrape_delay_s if delay is None else delay
    budget = s.scrape_time_budget_s if time_budget_s is None else time_budget_s
    started = time.monotonic()
    # A worker killed by the time limit or a restart leaves its run "running" forever: close those out first.
    db.execute(update(ScrapeRun).where(ScrapeRun.status == "running", ScrapeRun.started_at < now() - timedelta(hours=2))
               .values(status="failed", finished_at=now(), note="Interrupted (worker restarted or time limit hit)."))
    run = ScrapeRun(site=site, status="running", stats={})
    db.add(run)
    db.commit()
    stats = {"urls_found": 0, "known": 0, "new_candidates": 0, "parsed": 0, "saved_new": 0, "merged_duplicates": 0,
             "closed": 0, "no_jsonld": 0, "blocked": 0, "expired_stale": 0}
    try:
        urls, extra = DISCOVER[site](client, delay)
        stats["urls_found"] = len(urls)
        stats.update(extra)
        by_key = {url_dedup_key(scraping.canonical_offer_url(site, u)): u for u in urls}
        known: set[str] = set()
        keys = list(by_key)
        for i in range(0, len(keys), 500):
            known.update(db.scalars(select(ExternalJob.dedup_key).where(ExternalJob.dedup_key.in_(keys[i:i + 500]))))
        stats["known"] = len(known)
        for i in range(0, len(known), 500):  # seen again today: refresh, and bring back stale (not "closed") ones
            chunk = list(known)[i:i + 500]
            db.execute(update(ExternalJob).where(ExternalJob.dedup_key.in_(chunk), ExternalJob.status.notin_(["closed", "skipped"]))
                       .values(last_seen_at=now(), status="active"))
        db.commit()

        todo = [u for k, u in by_key.items() if k not in known][:max_new]
        stats["new_candidates"] = len(todo)
        for i in range(0, len(todo), BATCH):
            if time.monotonic() - started > budget:
                stats["stopped_by_time_budget"] = True
                break
            out = scraping.scrape_detail_urls(todo[i:i + BATCH], client=client, delay=delay)
            for key in ("no_jsonld", "blocked"):
                stats[key] += out["stats"][key]
            stats["closed"] += out["stats"]["expired"]
            for job in out["jobs"]:
                key = url_dedup_key(job["url"])
                saved = save_external_job(db, job)
                if saved is None:
                    continue
                stats["parsed"] += 1
                if saved.dedup_key == key:
                    stats["saved_new"] += 1
                else:
                    stats["merged_duplicates"] += 1
            for url in out["unreadable"]:  # not an offer: remember it, fetch it never again
                save_skipped(db, scraping.canonical_offer_url(site, url))
            for job in out["closed"]:  # remember them so tomorrow's run does not fetch them again
                saved = save_external_job(db, job)
                if saved is not None and saved.dedup_key == url_dedup_key(job["url"]):
                    saved.status = "closed"
            db.commit()
            if out["stats"]["blocked"] >= BATCH // 2:
                stats["stopped_blocked"] = True
                break
        stats["expired_stale"] = expire_stale_external_jobs(db)
        run.status, run.note = _status(stats)
    except Exception as exc:  # noqa: BLE001 -- a crash is recorded, never raised into the scheduler
        db.rollback()
        log.exception("scrape %s failed", site)
        run.status, run.note = "failed", f"{type(exc).__name__}: {exc}"[:500]
    run.stats, run.finished_at = stats, now()
    db.merge(run)
    db.commit()
    return run
