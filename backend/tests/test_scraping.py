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
