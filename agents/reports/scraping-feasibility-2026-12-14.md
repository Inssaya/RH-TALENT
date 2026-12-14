# Phase 2 feasibility check: robots.txt + raw HTML, 5 Moroccan job sites

Date: 2026-12-14. Run from a cloud container (no Docker, no API keys), honest User-Agent
`TalentMatchBot/1.0 (student PFA project)`, plain `curl` only. One request per URL, no retries
with other identities. Re-run this from the ASUS/Mehdi machine before deciding: a block seen from a
datacenter IP can differ from one seen from a home connection.

| Site | robots.txt for our bot | Raw HTML reachable? | Verdict |
|---|---|---|---|
| ReKrute | No `User-agent: *` group, `TalentMatchBot` not named, so allowed by default. BUT it explicitly `Disallow`s `/offres.html` and `/fr/offres.html` (the listing pages) for Bingbot, OpenAI, Anthropic and other bots. | **No.** `GET /offres.html` and `/fr/offres.html` returned `403 "Access denied."` (WAF) to the honest UA. | **Drop for now.** Operator signals it does not want bots on the listing pages and the WAF blocks us. Do not bypass with a browser UA. |
| Emploi.ma | `User-agent: *` -> `Allow: /` with `Content-Signal: search=yes, ai-train=no, use=reference` (Cloudflare managed). Named AI crawlers are disallowed. | **No.** `/recherche-jobs-maroc` returned `403` with a Cloudflare "Just a moment..." JS challenge page. Needs a real browser. | **Drop.** Would need a headless browser plus defeating a bot challenge. |
| Anapec.org | Not readable. | **Unknown.** TCP connection reset on `/robots.txt`, `/`, http and https, with and without `www`. | **Unverified.** Could be a block of the cloud IP range or a site problem. Retry from a home connection. |
| MarocAnnonces | `User-agent: *` -> `Disallow: /`. Only Googlebot/msnbot are allowed (and only to page 10). | Not fetched (disallowed). | **Drop.** Hard no. |
| Mjobs.ma | Not readable. | **Unknown.** Proxy returned 502 on `/robots.txt` and `/`. | **Unverified.** Retry from another network. |

## Takeaways
- Zero of five sites are confirmed scrapeable. Two are ruled out by robots.txt/WAF/JS challenge
  (ReKrute, Emploi.ma + MarocAnnonces), two are unverified (Anapec, Mjobs).
- Anapec (public agency, lowest legal risk) is the best candidate: someone needs to open its listing page in
  a browser, check robots.txt, "view source" and see whether job rows are in the HTML.
- Since three of five have anti-bot defences, the plan's premise (aggregate by scraping) is weaker than
  expected. Alternatives worth considering (product decision for the user): official feeds/APIs/sitemaps or
  RSS where a site offers them, partnership/contact requests, or keeping Phase 1 (Tavily) as the main source.
- The first scraper was NOT built against a real site for this reason. `backend/app/ai/scraping.py`
  contains only the site-independent layer (robots check, polite fetch, schema.org JobPosting parser).

## How to re-run
```
curl -A "TalentMatchBot/1.0 (student PFA project)" -L https://<site>/robots.txt
python -c "from app.ai.scraping import robots_allowed; print(robots_allowed('<listing url>'))"
curl -A "TalentMatchBot/1.0 (student PFA project)" -L '<listing url>' | grep -c -i '<job title you can see in browser>'
```
Count 0 in the raw HTML while the browser shows it = JS-rendered.
