"""Daily scraper runs, cross-site duplicates and expiry (real test database, mocked web)."""
import json
import pathlib
import re
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import delete, func, select

from app.ai import scrape_runner, scraping
from app.ai.external_jobs import content_key, expire_stale_external_jobs, save_external_job
from app.db import session_factory
from app.models import ExternalJob, ScrapeRun, now

FIX = pathlib.Path(__file__).parent / "fixtures"
LISTING = (FIX / "joblia_listing_REAL_trimmed.html").read_text(encoding="utf-8")
DETAIL = (FIX / "joblia_detail_REAL_trimmed.html").read_text(encoding="utf-8")
OLD_SLUG = "circet-morocco-recrute-2-stagiaires-pfe-en-data"
OLD_TITLE = "Circet Morocco recrute 2 stagiaires PFE en data"


@pytest.fixture()
def db():
    scraping._robots_cache.clear()
    scraping._last_hit.clear()
    with session_factory()() as s:
        s.execute(delete(ScrapeRun))
        s.execute(delete(ExternalJob))
        s.commit()
        yield s


class Web:
    """Fake internet. Records every non-robots request path so tests can assert what was (not) fetched."""

    def __init__(self, routes):
        self.routes, self.hits = routes, []
        self.client = httpx.Client(transport=httpx.MockTransport(self.handle))

    def handle(self, req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /wp-admin/\nDisallow: /api/")
        self.hits.append(url)
        for pattern, fn in self.routes:
            if re.search(pattern, url):
                out = fn(url)
                return out if isinstance(out, httpx.Response) else httpx.Response(200, text=out)
        return httpx.Response(404, text="")


def joblia_detail(url: str) -> str:
    slug = url.rstrip("/").rsplit("/", 1)[1]
    return DETAIL.replace(OLD_SLUG, slug).replace(OLD_TITLE, f"Stage PFE {slug}")


def joblia_web() -> Web:
    return Web([(r"/contrat/stage/page/\d+/", lambda u: "<html></html>"),
                (r"/contrat/stage/$", lambda u: LISTING),
                (r"/offres-emploi/[^/]+/$", joblia_detail)])


def test_joblia_run_saves_then_next_day_fetches_nothing(db):
    web = joblia_web()
    run = scrape_runner.run_site(db, "joblia", client=web.client, delay=0)
    assert run.status == "ok", run.note
    assert run.stats["urls_found"] == 3 and run.stats["saved_new"] == 3 and run.stats["known"] == 0
    assert db.scalar(select(func.count()).select_from(ExternalJob)) == 3
    detail_fetches = [h for h in web.hits if "/page/" not in h and not h.endswith("/contrat/stage/")]
    assert len(detail_fetches) == 3

    web.hits.clear()
    run2 = scrape_runner.run_site(db, "joblia", client=web.client, delay=0)
    assert run2.status == "ok"
    assert run2.stats["known"] == 3 and run2.stats["new_candidates"] == 0 and run2.stats["saved_new"] == 0
    assert [h for h in web.hits if "/page/" not in h and not h.endswith("/contrat/stage/")] == []  # no detail refetch
    assert db.scalar(select(func.count()).select_from(ScrapeRun)) == 2


def test_max_new_is_the_volume_dial(db):
    run = scrape_runner.run_site(db, "joblia", client=joblia_web().client, delay=0, max_new=2)
    assert run.stats["urls_found"] == 3 and run.stats["new_candidates"] == 2 and run.stats["saved_new"] == 2


def test_blocked_site_is_recorded_as_failed_not_raised(db):
    web = Web([(r".*", lambda u: httpx.Response(403, text="Access denied."))])
    run = scrape_runner.run_site(db, "joblia", client=web.client, delay=0)
    assert run.status == "failed" and "No offer URLs" in run.note
    assert db.scalar(select(func.count()).select_from(ExternalJob)) == 0


def test_layout_change_raises_a_warning(db):
    listing = "".join(f'<h2><a href="https://joblia.ma/offres-emploi/job-{i}/">Job {i}</a></h2>' for i in range(8))
    web = Web([(r"/contrat/stage/page/\d+/", lambda u: "<html></html>"),
               (r"/contrat/stage/$", lambda u: f"<html><body>{listing}</body></html>"),
               (r"/offres-emploi/[^/]+/$", lambda u: "<html><body>redesigned: no JobPosting block</body></html>")])
    run = scrape_runner.run_site(db, "joblia", client=web.client, delay=0)
    assert run.status == "warn" and run.stats["no_jsonld"] == 8
    # the pages that are not offers are remembered as "skipped": never fetched again, never shown
    again = scrape_runner.run_site(db, "joblia", client=web.client, delay=0)
    assert again.stats["known"] == 8 and again.stats["new_candidates"] == 0 and again.status == "ok"
    assert {j.status for j in db.scalars(select(ExternalJob))} == {"skipped"}


def test_interrupted_runs_are_closed_out(db):
    stuck = ScrapeRun(site="joblia", status="running", stats={}, started_at=now() - timedelta(hours=5))
    db.add(stuck)
    db.commit()
    scrape_runner.run_site(db, "joblia", client=Web([(r".*", lambda u: httpx.Response(403))]).client, delay=0)
    db.refresh(stuck)
    assert stuck.status == "failed" and "Interrupted" in stuck.note


def stagiaires_jobposting(offer_id: int, title: str, valid_through: str) -> str:
    ld = {"@context": "https://schema.org", "@type": "JobPosting", "title": title, "datePosted": "2026-12-10",
          "validThrough": valid_through, "url": f"https://stagiaires.ma/stage-emploi-maroc/{offer_id}",
          "hiringOrganization": {"@type": "Organization", "name": f"Company {offer_id}"},
          "employmentType": "INTERN", "description": "<p>Python and SQL internship</p>",
          "jobLocation": {"@type": "Place", "address": {"addressLocality": "Rabat", "addressCountry": "MA"}}}
    return f'<html><script type="application/ld+json">{json.dumps(ld)}</script></html>'


def test_stagiaires_matches_sitemap_urls_to_saved_urls_and_remembers_closed_offers(db):
    future = (now() + timedelta(days=30)).strftime("%Y-%m-%d")
    past = (now() - timedelta(days=3)).strftime("%Y-%m-%d")
    sitemap = ("<urlset>"
               "<url><loc>https://www.stagiaires.ma/stage-emploi-maroc/101-stage-data</loc></url>"
               "<url><loc>https://www.stagiaires.ma/stage-emploi-maroc/102-stage-vieux</loc></url></urlset>")
    web = Web([(r"offre-sitemap\.xml", lambda u: sitemap), (r"offre-sitemap2\.xml", lambda u: "<urlset></urlset>"),
               (r"/101-", lambda u: stagiaires_jobposting(101, "Stage Data", future)),
               (r"/102-", lambda u: stagiaires_jobposting(102, "Stage Ancien", past))])
    run = scrape_runner.run_site(db, "stagiaires", client=web.client, delay=0)
    assert run.status == "ok", run.note
    assert run.stats["saved_new"] == 1 and run.stats["closed"] == 1
    rows = {j.title: j.status for j in db.scalars(select(ExternalJob))}
    assert rows == {"Stage Data": "active", "Stage Ancien": "closed"}

    web.hits.clear()
    run2 = scrape_runner.run_site(db, "stagiaires", client=web.client, delay=0)
    assert run2.stats["known"] == 2 and run2.stats["new_candidates"] == 0  # sitemap url == saved url (id-based)
    assert not [h for h in web.hits if "/10" in h and "sitemap" not in h]
    assert {j.title: j.status for j in db.scalars(select(ExternalJob))}["Stage Ancien"] == "closed"  # never revived


def test_same_offer_on_two_sites_is_saved_once(db):
    job = {"title": "Stage PFE Data Engineer", "company_name": "Circet", "city": "Casablanca"}
    a = save_external_job(db, {**job, "url": "https://joblia.ma/offres-emploi/circet-data/"})
    b = save_external_job(db, {**job, "title": "stage pfe  data engineer", "city": "casablanca",
                               "url": "https://stagiaires.ma/stage-emploi-maroc/555"})
    assert b is not None and b.id == a.id
    assert db.scalar(select(func.count()).select_from(ExternalJob)) == 1
    other = save_external_job(db, {**job, "city": "Rabat", "url": "https://joblia.ma/offres-emploi/circet-data-rabat/"})
    assert other.id != a.id
    assert content_key("", "x", "y") == ""  # never merge on an empty title


def test_expiry_windows_and_reappearance(db):
    def add(slug, source, days_ago):
        j = save_external_job(db, {"title": f"Job {slug}", "company_name": slug, "url": f"https://{source}/{slug}"})
        j.last_seen_at = now() - timedelta(days=days_ago)
        return j
    old_scraped, fresh_scraped = add("a", "joblia.ma", 40), add("b", "joblia.ma", 10)
    web_old, web_mid = add("c", "bayt.com", 70), add("d", "bayt.com", 40)
    db.flush()
    assert expire_stale_external_jobs(db) == 2
    assert [old_scraped.status, fresh_scraped.status, web_old.status, web_mid.status] == \
        ["expired", "active", "expired", "active"]
    save_external_job(db, {"title": "Job a", "company_name": "a", "url": "https://joblia.ma/a"})  # seen again
    assert old_scraped.status == "active"
