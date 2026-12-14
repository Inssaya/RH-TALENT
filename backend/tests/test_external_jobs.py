"""Pure-function tests for ai/external_jobs.py (no DB, no network, no LLM)."""
import hashlib

import pytest

from app.ai.external_jobs import clean_url, normalize_contract_type, url_dedup_key


@pytest.fixture(scope="session", autouse=True)
def schema():  # override conftest's DB-creating fixture: these tests need no database
    yield


@pytest.mark.parametrize("raw,expected", [
    ("CDI", "permanent"), ("Temps plein", "permanent"), ("Full-time", "permanent"), ("full time", "permanent"),
    ("Contrat à durée indéterminée", "permanent"), ("Permanent", "permanent"),
    ("CDD", "fixed_term"), ("Contrat à durée déterminée (6 mois)", "fixed_term"), ("Intérim", "fixed_term"),
    ("Stage", "internship"), ("Internship", "internship"), ("Stagiaire", "internship"),
    ("Stage PFE", "internship_pfe"), ("Stage de fin d'études", "internship_pfe"), ("PFE", "internship_pfe"),
    ("Alternance", "apprenticeship"), ("Apprenticeship", "apprenticeship"),
    ("Freelance", "freelance"), ("Auto-entrepreneur", "freelance"),
    ("Premier emploi", "first_job"), ("Entry-level", "first_job"),
    ("Temps partiel", ""), ("Part-time", ""), ("", ""), (None, ""), ("Autre", ""), ("Bénévolat", ""),
    ("Internal transfer", ""),  # "intern" must not match inside a longer word
])
def test_normalize_contract_type(raw, expected):
    assert normalize_contract_type(raw) == expected


def test_normalized_values_are_valid_schema_values():
    from typing import get_args

    from app.schemas import JobDraft
    allowed = set(get_args(JobDraft.model_fields["contract_type"].annotation))
    for raw in ["CDI", "CDD", "Stage", "Stage PFE", "Alternance", "Freelance", "Premier emploi", "x"]:
        assert normalize_contract_type(raw) in allowed


def test_clean_url_strips_tracking_but_keeps_real_params():
    url = "https://Example.com/jobs/view?id=42&utm_source=news&utm_medium=email&gclid=abc&lang=fr#apply"
    assert clean_url(url) == "https://Example.com/jobs/view?id=42&lang=fr"
    assert clean_url("https://x.ma/offre/12?ref=99") == "https://x.ma/offre/12?ref=99"  # ref can be a real id


def test_dedup_key_ignores_tracking_fragment_and_case():
    a = "https://site.ma/offre/123"
    b = "https://SITE.ma/offre/123?utm_source=google&utm_campaign=x#top"
    assert url_dedup_key(a) == url_dedup_key(b)
    assert url_dedup_key(a) != url_dedup_key("https://site.ma/offre/124")
    assert url_dedup_key("https://site.ma/o?id=1") != url_dedup_key("https://site.ma/o?id=2")


def test_dedup_key_backward_compatible_for_plain_urls():
    url = "https://www.bayt.com/en/morocco/jobs/backend-developer-12345/"
    assert url_dedup_key(url) == hashlib.sha256(url.strip().lower().encode()).hexdigest()
