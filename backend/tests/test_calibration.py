"""Calibration helpers (pure functions, no DB)."""
import pytest

from app.ai.calibration import auc, occupation_family, recommend_bounds, summarize, youden_threshold


@pytest.fixture(scope="session", autouse=True)
def schema():
    yield


@pytest.mark.parametrize("title,family", [
    ("Stage PFE Data Scientist", "data_ai"), ("Ingénieur Machine Learning", "data_ai"),
    ("Cybersecurity analyst SOC", "cyber"), ("Développeur Full Stack", "software"),
    ("Comptable junior", "finance"), ("Stagiaire RH et recrutement", "hr"),
    ("Community manager", "marketing"), ("Business developer", "sales"),
    ("Technicien de maintenance", "industry"), ("Chauffeur livreur", None), ("", None),
])
def test_occupation_family(title, family):
    assert occupation_family(title) == family


def test_auc_perfect_random_and_ties():
    assert auc([0.9, 0.8], [0.1, 0.2]) == 1.0
    assert auc([0.1, 0.2], [0.9, 0.8]) == 0.0
    assert auc([0.5], [0.5]) == 0.5


def test_threshold_and_bounds_separate_the_classes():
    pos, neg = [0.6, 0.7, 0.8, 0.5], [0.1, 0.2, 0.3, 0.15]
    assert 0.3 < youden_threshold(pos, neg) <= 0.5
    low, high = recommend_bounds(pos, neg)
    assert low < high and 0.1 <= low <= 0.3 and 0.5 <= high <= 0.8
    assert summarize(pos, neg)["auc"] == 1.0
