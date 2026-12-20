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
