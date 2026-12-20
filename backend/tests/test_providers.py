"""OCR provider selection (no DB, no network)."""
import httpx
import pytest

from app.ai import parsing
from app.config import Settings


@pytest.fixture(scope="session", autouse=True)
def schema():  # no database needed
    yield


def _settings(monkeypatch, **kw):
    s = Settings(_env_file=None, **kw)
    monkeypatch.setattr(parsing, "get_settings", lambda: s)


def test_ocr_skipped_when_chat_provider_is_not_mistral(monkeypatch):
    _settings(monkeypatch, mistral_api_key="sk-openai", mistral_base_url="https://api.openai.com/v1")
    called = []
    monkeypatch.setattr(httpx, "post", lambda *a, **k: called.append(a) or None)
    assert parsing._ocr_mistral(b"x", "image/png") is None
    assert called == []  # no request is sent to a provider that has no /ocr endpoint


def test_ocr_has_its_own_settings(monkeypatch):
    _settings(monkeypatch, mistral_api_key="sk-openai", mistral_base_url="https://api.openai.com/v1",
              ocr_api_key="mistral-key", ocr_base_url="https://api.mistral.ai/v1")
    seen = {}

    def fake_post(url, **kw):
        seen["url"], seen["auth"] = url, kw["headers"]["Authorization"]
        return httpx.Response(200, json={"pages": [{"markdown": "hello"}]}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)
    assert parsing._ocr_mistral(b"x", "image/png") == ("hello", 0.9)
    assert seen == {"url": "https://api.mistral.ai/v1/ocr", "auth": "Bearer mistral-key"}


def test_ocr_reuses_mistral_settings_by_default(monkeypatch):
    _settings(monkeypatch, mistral_api_key="k")
    seen = {}

    def fake_post(url, **kw):
        seen["url"] = url
        return httpx.Response(200, json={"pages": []}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)
    parsing._ocr_mistral(b"x", "application/pdf")
    assert seen["url"] == "https://api.mistral.ai/v1/ocr"


# ---- embeddings: bge-m3 behind the embedding service ----
def _bge_settings(monkeypatch):
    from app.ai import embeddings
    s = Settings(_env_file=None, embeddings_provider="bge-m3", embed_url="http://embed:8001", embedding_dim=4)
    monkeypatch.setattr(embeddings, "get_settings", lambda: s)
    embeddings._remote_one.cache_clear()
    return embeddings


def test_embed_uses_service_and_caches_repeated_text(monkeypatch):
    emb = _bge_settings(monkeypatch)
    calls = []

    def fake_post(url, json, timeout):
        calls.append(json["texts"])
        return httpx.Response(200, json={"vectors": [[3.0, 4.0, 0.0, 0.0]] * len(json["texts"])},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)
    v = emb.embed("same experience text")
    assert v == pytest.approx([0.6, 0.8, 0.0, 0.0])  # normalised and padded to the configured dimension
    emb.embed("same experience text")
    assert calls == [["same experience text"]]  # the second call is served from the cache
    assert len(emb.embed_many(["a", "b", "c"], batch=2)) == 3 and [len(c) for c in calls[1:]] == [2, 1]


def test_embed_never_falls_back_to_hash_vectors(monkeypatch):
    emb = _bge_settings(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda s: None)

    def down(url, json, timeout):
        raise httpx.ConnectError("service down")

    monkeypatch.setattr(httpx, "post", down)
    with pytest.raises(RuntimeError, match="embedding service unavailable"):
        emb.embed("anything")


def test_empty_ai_search_floor_in_env_means_unset():
    """.env.example ships `AI_SEARCH_MIN_COS=` (empty): it must not crash the app at startup."""
    assert Settings(ai_search_min_cos="").ai_search_min_cos is None
    assert Settings(ai_search_min_cos="0.45").ai_search_min_cos == 0.45


def test_llm_kinds_allowlist_limits_which_features_may_call_the_model(monkeypatch):
    from app.ai import llm
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "mistral_api_key", "k")
    monkeypatch.setattr(get_settings(), "llm_kinds", "interview_generate, external_job_extract")
    assert llm.kind_allowed("interview_generate") and not llm.kind_allowed("interview_eval")
    assert llm.complete_json("interview_eval", "v", "s", "u") is None  # blocked before any network call
    monkeypatch.setattr(get_settings(), "llm_kinds", "")
    assert llm.kind_allowed("interview_eval")


def test_extracted_external_job_fields_must_appear_in_the_source_text(monkeypatch):
    from app.ai import external_jobs as ej
    monkeypatch.setattr("app.ai.llm.complete_json", lambda *a, **k: {
        "title": "Data Engineer", "company_name": "Google", "city": "Casablanca",
        "skills": ["Python", "Kubernetes"], "description": "x"})
    snippet = {"url": "https://example.org/j/1", "title": "Data Engineer - Acme",
               "content": "Acme recrute un Data Engineer a Casablanca. Python, SQL."}
    out = ej.extract_job(snippet)
    assert out["title"] == "Data Engineer" and out["city"] == "Casablanca"
    assert out["company_name"] is None            # "Google" is not in the text: invented, dropped
    assert out["skills"] == ["Python"]            # "Kubernetes" is not in the text: dropped
