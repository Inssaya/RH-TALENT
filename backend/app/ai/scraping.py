"""Phase 2 (direct scraping): the site-INDEPENDENT layer.

Deliberately contains no per-site CSS selectors yet: as of 2026-12-14 none of the five candidate sites was
confirmed both allowed and reachable (see agents/reports/scraping-feasibility-2026-12-14.md). What is here is
what any site will need, and is testable offline:

- robots_allowed(): honours robots.txt, fails closed.
- fetch_html(): honest User-Agent, per-domain delay, timeout; gives up (returns None) on 401/403/429 or a
  bot-challenge page. It never retries under another identity and never tries to get past a block.
- parse_jobposting_jsonld(): reads schema.org JobPosting JSON-LD, which many job sites embed for Google Jobs.
  Free, no LLM, and stable across redesigns, so it is the first rung of the extraction cost ladder.
- links_matching(): pull job-detail URLs off a listing page by href pattern.
"""
import json
import re
import time
import urllib.parse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from .external_jobs import normalize_contract_type
from .guard import redact_pii
from .skills import taxonomy

USER_AGENT = "TalentMatchBot/1.0 (student PFA project)"
REQUEST_DELAY_S = 3.0  # minimum gap between two requests to the same host
TIMEOUT_S = 20

_last_hit: dict[str, float] = {}
_robots_cache: dict[str, RobotFileParser | None] = {}
_CHALLENGE_MARKERS = ("just a moment...", "cf-challenge", "challenges.cloudflare.com", "access denied")


def _robots_for(url: str, client: httpx.Client | None = None) -> RobotFileParser | None:
    """Parsed robots.txt for the URL's host, or None if it could not be read (-> treated as disallow)."""
    p = urllib.parse.urlsplit(url)
    origin = f"{p.scheme}://{p.netloc}"
    if origin in _robots_cache:
        return _robots_cache[origin]
    rp: RobotFileParser | None
    try:
        r = (client or httpx).get(f"{origin}/robots.txt", headers={"User-Agent": USER_AGENT},
                                  timeout=TIMEOUT_S, follow_redirects=True)
        if r.status_code in (401, 403):
            rp = RobotFileParser()
            rp.parse(["User-agent: *", "Disallow: /"])
        elif r.status_code >= 500:
            rp = None
        elif r.status_code >= 400:  # no robots.txt: everything allowed (RFC 9309)
            rp = RobotFileParser()
            rp.parse([])
        else:
            rp = RobotFileParser()
            rp.parse(r.text.splitlines())
    except httpx.HTTPError:
        rp = None
    _robots_cache[origin] = rp
    return rp


def robots_allowed(url: str, user_agent: str = USER_AGENT, client: httpx.Client | None = None) -> bool:
    """True only if robots.txt was read and allows this URL. Unreadable robots.txt -> False."""
    rp = _robots_for(url, client)
    return bool(rp and rp.can_fetch(user_agent, url))


def looks_blocked(status: int, body: str) -> bool:
    if status in (401, 403, 429):
        return True
    head = body[:3000].lower()
    return any(m in head for m in _CHALLENGE_MARKERS) and len(body) < 20000


def fetch_html(url: str, client: httpx.Client | None = None, delay: float = REQUEST_DELAY_S) -> str | None:
    """Polite GET. None when robots disallows, the request fails, or the site blocks/challenges us."""
    if not robots_allowed(url, client=client):
        return None
    host = urllib.parse.urlsplit(url).netloc
    wait = _last_hit.get(host, 0) + delay - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_hit[host] = time.monotonic()
    try:
        r = (client or httpx).get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S,
                                  follow_redirects=True)
    except httpx.HTTPError:
        return None
    if looks_blocked(r.status_code, r.text) or r.status_code >= 400:
        return None
    return r.text


def links_matching(html: str, base_url: str, pattern: str, limit: int = 50) -> list[str]:
    """Absolute, de-duplicated URLs of <a href> whose absolute URL matches `pattern` (regex), in page order."""
    rx = re.compile(pattern)
    seen: dict[str, None] = {}
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        u = urllib.parse.urljoin(base_url, a["href"]).split("#")[0]
        if rx.search(u):
            seen.setdefault(u)
        if len(seen) >= limit:
            break
    return list(seen)


def _jsonld_blocks(html: str) -> list[dict]:
    out: list[dict] = []

    def walk(node):
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            t = node.get("@type")
            if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                out.append(node)
            walk(node.get("@graph", []))

    for tag in BeautifulSoup(html, "html.parser").find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(tag.string or tag.get_text() or ""))
        except (ValueError, TypeError):
            continue
    return out


def _text(v) -> str:
    v = str(v or "")
    if "<" not in v:  # plain text (e.g. a URL): skip the HTML parser
        return re.sub(r"\s+", " ", v).strip()
    return re.sub(r"\s+", " ", BeautifulSoup(v, "html.parser").get_text(" ")).strip()


def parse_jobposting_jsonld(html: str, url: str) -> list[dict]:
    """schema.org JobPosting blocks -> dicts shaped like external_jobs.extract_job() output (feed straight into
    save_external_job). Missing fields stay empty, nothing is guessed. Description goes through PII redaction."""
    jobs = []
    for b in _jsonld_blocks(html):
        org = b.get("hiringOrganization")
        company = _text(org.get("name") if isinstance(org, dict) else org)
        loc = b.get("jobLocation")
        loc = loc[0] if isinstance(loc, list) and loc else loc
        addr = loc.get("address") if isinstance(loc, dict) else None
        addr = addr if isinstance(addr, dict) else {}
        country = addr.get("addressCountry")
        country = _text(country.get("name") if isinstance(country, dict) else country)
        etype = b.get("employmentType")
        etype = " ".join(etype) if isinstance(etype, list) else (etype or "")
        # schema.org uses FULL_TIME / PART_TIME / CONTRACTOR / TEMPORARY / INTERN
        etype = etype.replace("_", " ").replace("CONTRACTOR", "contractor")
        description = _text(b.get("description"))
        title = _text(b.get("title"))
        found = taxonomy().find_in_text(f"{title} {description}")
        jobs.append({
            "url": _text(b.get("url")) or url,
            "title": title,
            "company_name": company,
            "city": _text(addr.get("addressLocality")),
            "country": country,
            "remote": "remote" if str(b.get("jobLocationType", "")).upper() == "TELECOMMUTE" else None,
            "contract_type": normalize_contract_type(f"{etype} {title}"),  # title catches "stage PFE"
            "description": redact_pii(description)[:600],
            "skills": [taxonomy().label(sid) for sid in found],
            "posted_at": _text(b.get("datePosted")) or None,
            "valid_through": _text(b.get("validThrough")) or None,
        })
    return jobs


def scrape_detail_urls(urls: list[str], client: httpx.Client | None = None, delay: float = REQUEST_DELAY_S) -> dict:
    """Fetch each detail URL politely and parse its JobPosting JSON-LD. Skips expired offers (validThrough in
    the past). Returns {"jobs": [...], "stats": {...}} like scrape_joblia."""
    stats = {"urls": 0, "parsed": 0, "no_jsonld": 0, "blocked": 0, "expired": 0}
    jobs: list[dict] = []
    closed: list[dict] = []  # offers whose validThrough already passed (kept so they are not re-fetched every day)
    unreadable: list[str] = []  # pages without any JobPosting block (news posts, "spontaneous applications", ...)
    today = time.strftime("%Y-%m-%d")
    for u in urls:
        stats["urls"] += 1
        html = fetch_html(u, client=client, delay=delay)
        if html is None:
            stats["blocked"] += 1
            continue
        parsed = parse_jobposting_jsonld(html, u)
        if not parsed:
            stats["no_jsonld"] += 1
            unreadable.append(u)
            continue
        if (parsed[0]["valid_through"] or "9999")[:10] < today:
            stats["expired"] += 1
            closed.append(parsed[0])
            continue
        jobs.append(parsed[0])
        stats["parsed"] += 1
    return {"jobs": jobs, "closed": closed, "unreadable": unreadable, "stats": stats}


def canonical_offer_url(site: str, url: str) -> str:
    """The URL form stored for an offer, so a listing/sitemap URL can be matched with what the detail page's
    JSON-LD reported (stagiaires.ma: sitemap has www + slug, the JSON-LD url is `stagiaires.ma/.../<id>`)."""
    if site == "stagiaires":
        m = re.search(r"/stage-emploi-maroc/(\d+)", url)
        if m:
            return f"https://stagiaires.ma/stage-emploi-maroc/{m.group(1)}"
    return url


# --------------------------------------------------------------------------------------------------------
# Site: stagiaires.ma (internships / first jobs). Checked 2026-12-19: robots.txt `*` allows everything except
# /api/ and URLs with a query string, Crawl-delay 1, and it publishes its offer sitemaps; every detail page
# embeds a schema.org JobPosting. So: sitemap -> detail pages -> JSON-LD, no CSS selectors, no LLM.
# --------------------------------------------------------------------------------------------------------
STAGIAIRES_SITEMAPS = ["https://www.stagiaires.ma/offre-sitemap.xml", "https://www.stagiaires.ma/offre-sitemap2.xml"]
_STAGIAIRES_OFFER = r"^https://www\.stagiaires\.ma/stage-emploi-maroc/\d+-[^/?#]+$"


def stagiaires_offer_urls(client: httpx.Client | None = None, delay: float = 2.0) -> list[str]:
    """Offer URLs from the published sitemaps, in sitemap order (newest first), de-duplicated."""
    rx = re.compile(_STAGIAIRES_OFFER)
    seen: dict[str, None] = {}
    for sm in STAGIAIRES_SITEMAPS:
        xml = fetch_html(sm, client=client, delay=delay)
        for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml or ""):
            if rx.search(loc):
                seen.setdefault(loc)
    return list(seen)


# --------------------------------------------------------------------------------------------------------
# Site: joblia.ma (internships / PFE). Checked 2026-12-14: robots.txt allows `*` (only /wp-admin/ disallowed),
# listing pages are server-rendered, and every detail page embeds a schema.org JobPosting block, so no CSS
# selectors and no LLM are needed. See agents/reports/scraping-feasibility-2026-12-14.md.
# --------------------------------------------------------------------------------------------------------
JOBLIA_LISTING = "https://joblia.ma/offres-emploi/contrat/stage/"
_JOBLIA_JOB = r"^https://joblia\.ma/offres-emploi/(?!secteur/|contrat/|ville/|page/)[^/]+/$"


def joblia_listing_url(page: int = 1) -> str:
    return JOBLIA_LISTING if page <= 1 else f"{JOBLIA_LISTING}page/{page}/"


def list_job_urls_joblia(html: str, base_url: str = JOBLIA_LISTING) -> list[str]:
    """Job-detail URLs on one listing page (the <h2><a> cards), in page order, de-duplicated."""
    rx = re.compile(_JOBLIA_JOB)
    seen: dict[str, None] = {}
    for h2 in BeautifulSoup(html, "html.parser").find_all("h2"):
        a = h2.find("a", href=True)
        if a:
            u = urllib.parse.urljoin(base_url, a["href"])
            if rx.search(u):
                seen.setdefault(u)
    return list(seen)


def scrape_joblia(max_pages: int = 2, max_jobs: int = 20, client: httpx.Client | None = None,
                  delay: float = REQUEST_DELAY_S, start_page: int = 1) -> dict:
    """Scrape internship offers. Returns {"jobs": [extract_job-shaped dicts], "stats": {...}}; saving is the
    caller's job (external_jobs.save_external_job). stats feeds the per-site health row (plan item 8):
    pages, urls, parsed, no_jsonld (a rise means the site changed), blocked."""
    stats = {"pages": 0, "urls": 0, "parsed": 0, "no_jsonld": 0, "blocked": 0}
    jobs: list[dict] = []
    for page in range(start_page, start_page + max_pages):
        html = fetch_html(joblia_listing_url(page), client=client, delay=delay)
        if html is None:
            stats["blocked"] += 1
            break
        stats["pages"] += 1
        urls = list_job_urls_joblia(html)
        if not urls:  # empty page = end of pagination
            break
        for u in urls:
            if len(jobs) >= max_jobs:
                break
            stats["urls"] += 1
            detail = fetch_html(u, client=client, delay=delay)
            if detail is None:
                stats["blocked"] += 1
                continue
            parsed = parse_jobposting_jsonld(detail, u)
            if not parsed:
                stats["no_jsonld"] += 1
                continue
            jobs.append(parsed[0])
            stats["parsed"] += 1
        if len(jobs) >= max_jobs:
            break
    return {"jobs": jobs, "stats": stats}
