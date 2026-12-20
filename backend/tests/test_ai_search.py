"""AI search relevance floor: its own setting when set, SEM_LOW otherwise."""
import uuid

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

from .conftest import published_job, register


def test_ai_search_floor_can_be_set_separately_from_sem_low(client, monkeypatch):
    register(client, f"search-{uuid.uuid4().hex[:8]}@acme.example.org")
    job = published_job(client)
    anon, s = TestClient(app), get_settings()
    ask = lambda: anon.get("/api/public/jobs", params={"q": job["title"], "mode": "ai"}).json()["items"]  # noqa: E731

    monkeypatch.setattr(s, "sem_low", 0.999)            # a floor nothing can pass
    monkeypatch.setattr(s, "ai_search_min_cos", None)   # unset: falls back to sem_low
    assert ask() == []
    monkeypatch.setattr(s, "ai_search_min_cos", -1.0)   # its own floor: everything passes
    assert any(j["slug"] == job["slug"] for j in ask())
    monkeypatch.setattr(s, "ai_search_min_cos", 0.999)  # and its own floor can also be strict
    assert ask() == []


def test_ai_search_degrades_to_keyword_search_when_the_embedding_service_is_down(client, monkeypatch):
    from app.routers import public
    register(client, f"down-{uuid.uuid4().hex[:8]}@acme.example.org")
    job = published_job(client)

    def down(_text):
        raise RuntimeError("embedding service unavailable")
    monkeypatch.setattr(public, "embed", down)
    r = TestClient(app).get("/api/public/jobs", params={"q": job["title"], "mode": "ai"})
    assert r.status_code == 200  # not a 500
    assert any(j["slug"] == job["slug"] for j in r.json()["items"])  # keyword match on the title still finds it


def test_external_jobs_live_in_their_own_section(client):
    from app.ai.embeddings import embed
    from app.db import session_factory
    from app.models import ExternalJob

    tag = uuid.uuid4().hex[:8]
    title = f"Zorblax Quantum Welder {tag}"
    with session_factory()() as db:
        db.add(ExternalJob(slug=f"ext-{tag}", title=title, company_name="Elsewhere Inc", city="Rabat",
                           source_name="somesite.example", source_url=f"https://somesite.example/{tag}",
                           dedup_key=uuid.uuid4().hex + uuid.uuid4().hex, embedding=embed(title)))
        db.commit()
    anon = TestClient(app)
    # not in the platform's own list ...
    assert not any(j["title"] == title for j in anon.get("/api/public/jobs", params={"q": title}).json()["items"])
    # ... but found in the external section, by keyword and by description (AI) search
    kw = anon.get("/api/public/external-jobs", params={"q": title}).json()["items"]
    assert any(j["title"] == title and j["external_url"].endswith(tag) for j in kw)
    ai = anon.get("/api/public/external-jobs", params={"q": title, "mode": "ai"}).json()["items"]
    assert any(j["title"] == title for j in ai)


def test_organization_directory_and_recruiter_inbox(client):
    register(client, f"inbox-{uuid.uuid4().hex[:8]}@acme.example.org")
    job = published_job(client)
    anon = TestClient(app)
    orgs = anon.get("/api/public/organizations").json()
    assert any(o["open_jobs"] >= 1 for o in orgs)
    slug = next(o["slug"] for o in orgs if o["open_jobs"] >= 1)
    detail = anon.get(f"/api/public/organizations/{slug}").json()
    assert detail["jobs"] and anon.get("/api/public/organizations/nope-nope").status_code == 404
    r = client.get("/api/applications")  # the recruiter's inbox: only their own organization, empty is fine
    assert r.status_code == 200 and {"total", "page", "items"} <= set(r.json())
    assert anon.get("/api/applications").status_code in (401, 403)
    assert job["slug"]
