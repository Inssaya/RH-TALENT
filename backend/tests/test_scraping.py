"""Offline tests for ai/scraping.py (no DB, no network): httpx.MockTransport stands in for the web."""
import pathlib

import httpx
import pytest

from app.ai import scraping

FIX = pathlib.Path(__file__).parent / "fixtures" / "jobposting_jsonld_SYNTHETIC.html"


@pytest.fixture(scope="session", autouse=True)
def schema():  # no DB needed
    yield


@pytest.fixture(autouse=True)
def _reset():
    scraping._robots_cache.clear()
    scraping._last_hit.clear()


def client(routes: dict[str, tuple[int, str]]) -> httpx.Client:
    def handler(req: httpx.Request) -> httpx.Response:
        status, body = routes.get(req.url.path, (404, ""))
        assert req.headers["user-agent"] == scraping.USER_AGENT
        return httpx.Response(status, text=body)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_robots_disallow_all_and_unreadable_fail_closed():
    c = client({"/robots.txt": (200, "User-agent: *\nDisallow: /")})
    assert not scraping.robots_allowed("https://a.test/jobs", client=c)
    scraping._robots_cache.clear()
    assert not scraping.robots_allowed("https://a.test/jobs", client=client({"/robots.txt": (503, "")}))
    scraping._robots_cache.clear()
    assert not scraping.robots_allowed("https://a.test/jobs", client=client({"/robots.txt": (403, "")}))


def test_robots_allow_and_missing_file_allowed():
    c = client({"/robots.txt": (200, "User-agent: *\nDisallow: /admin")})
    assert scraping.robots_allowed("https://a.test/jobs", client=c)
    assert not scraping.robots_allowed("https://a.test/admin/x", client=c)
    scraping._robots_cache.clear()
    assert scraping.robots_allowed("https://b.test/jobs", client=client({}))  # robots 404 -> allowed


def test_fetch_html_respects_robots_and_gives_up_on_blocks():
    ok = client({"/robots.txt": (404, ""), "/p": (200, "<html>hi</html>")})
    assert scraping.fetch_html("https://a.test/p", client=ok, delay=0) == "<html>hi</html>"
    scraping._robots_cache.clear()
    waf = client({"/robots.txt": (404, ""), "/p": (403, "Access denied.")})
    assert scraping.fetch_html("https://a.test/p", client=waf, delay=0) is None
    scraping._robots_cache.clear()
    cf = client({"/robots.txt": (404, ""), "/p": (200, "<title>Just a moment...</title>")})
    assert scraping.fetch_html("https://a.test/p", client=cf, delay=0) is None
    scraping._robots_cache.clear()
    dis = client({"/robots.txt": (200, "User-agent: *\nDisallow: /"), "/p": (200, "x")})
    assert scraping.fetch_html("https://a.test/p", client=dis, delay=0) is None


def test_links_matching_dedups_and_absolutizes():
    html = FIX.read_text(encoding="utf-8")
    assert scraping.links_matching(html, "https://jobs.example.test/liste", r"/offre/\d+") == [
        "https://jobs.example.test/offre/42", "https://jobs.example.test/offre/43"]


def test_parse_jobposting_jsonld_fixture():
    (job,) = scraping.parse_jobposting_jsonld(FIX.read_text(encoding="utf-8"), "https://fallback.test/")
    assert job["title"] == "Développeur Python"
    assert job["company_name"] == "Exemple SA"
    assert (job["city"], job["country"]) == ("Casablanca", "MA")
    assert job["contract_type"] == "permanent"  # FULL_TIME -> schema vocabulary
    assert job["url"].startswith("https://jobs.example.test/offre/42")
    assert "rh@exemple.test" not in job["description"]  # PII redacted
    assert job["posted_at"] == "2026-12-01"
    assert any(s.lower() == "python" for s in job["skills"])


def test_parse_jobposting_ignores_pages_without_jobposting():
    assert scraping.parse_jobposting_jsonld("<html><script type='application/ld+json'>{bad</script></html>", "u") == []


# ---- joblia.ma (real, trimmed pages saved 2026-12-14) ----
LIST = pathlib.Path(__file__).parent / "fixtures" / "joblia_listing_REAL_trimmed.html"
DETAIL = pathlib.Path(__file__).parent / "fixtures" / "joblia_detail_REAL_trimmed.html"


def test_joblia_listing_urls():
    urls = scraping.list_job_urls_joblia(LIST.read_text(encoding="utf-8"))
    assert len(urls) == 3
    assert all(u.startswith("https://joblia.ma/offres-emploi/") and u.endswith("/") for u in urls)
    assert not any("/secteur/" in u or "/contrat/" in u or "/page/" in u for u in urls)
    assert scraping.joblia_listing_url(1) == scraping.JOBLIA_LISTING
    assert scraping.joblia_listing_url(3).endswith("/stage/page/3/")


def test_joblia_detail_parse_no_llm_needed():
    (job,) = scraping.parse_jobposting_jsonld(DETAIL.read_text(encoding="utf-8"), "https://joblia.ma/x")
    assert job["title"] == "Circet Morocco recrute 2 stagiaires PFE en data"
    assert job["company_name"] == "Circet"
    assert job["city"] == "Casablanca"
    assert job["contract_type"] == "internship_pfe"  # INTERN + "PFE" in title
    assert job["posted_at"] == "2026-11-26"
    assert {"Python", "SQL"} <= set(job["skills"])


def test_scrape_joblia_end_to_end_offline():
    listing, detail = LIST.read_text(encoding="utf-8"), DETAIL.read_text(encoding="utf-8")

    def handler(req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if p == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /wp-admin/")
        if p == "/offres-emploi/contrat/stage/":
            return httpx.Response(200, text=listing)
        if p.startswith("/offres-emploi/contrat/stage/page/"):
            return httpx.Response(200, text="<html></html>")  # empty page ends pagination
        return httpx.Response(200, text=detail)
    c = httpx.Client(transport=httpx.MockTransport(handler))
    out = scraping.scrape_joblia(max_pages=3, max_jobs=10, client=c, delay=0)
    assert out["stats"] == {"pages": 2, "urls": 3, "parsed": 3, "no_jsonld": 0, "blocked": 0}
    assert len(out["jobs"]) == 3 and out["jobs"][0]["contract_type"] == "internship_pfe"
