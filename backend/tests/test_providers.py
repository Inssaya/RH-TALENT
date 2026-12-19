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
