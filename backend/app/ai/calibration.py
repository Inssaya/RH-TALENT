"""Embedding calibration: how well do CV<->job cosines separate relevant from irrelevant pairs?

Used when the embeddings provider changes (hash -> bge-m3): `sem_low` / `sem_high` / `exp_relevance_cos` are cosine
values and mean different things for different providers.

Labels. There are no human-rated pairs yet, so `occupation_family()` gives a PROXY label from the job/CV title
(same family = relevant, different family = irrelevant). It is deliberately based on the title only, while the
embeddings see the whole text. It is still a proxy: a person's rating file (`--pairs`) overrides it, and the report
says which kind of labels were used.
"""
import re

import numpy as np

from .textutil import fold

_FAMILIES: list[tuple[str, str]] = [
    ("cyber", r"cyber|securite|security|\bsoc\b|pentest|infosec|\bssi\b|vulnerab"),
    ("data_ai", r"\bdata\b|donnees|\bai\b|\bia\b|machine learning|\bml\b|\bnlp\b|deep learning|intelligence artificielle|analytics|power bi|\bbi\b|statisti|scientist"),
    ("sales", r"commercial|\bsales\b|\bvente|business developer|account manager|relation client|customer"),
    ("software", r"developpeu|developer|software|full ?stack|front ?end|back ?end|\bweb\b|mobile|devops|logiciel|programm|\bcloud\b|\bit\b|informatique|reseau"),
    ("finance", r"financ|compta|accountan|accounting|audit|tresor|controle de gestion|controleur|banque|bank|fiscal|\bpaie\b|comptable"),
    ("hr", r"\brh\b|ressources humaines|recrut|\btalent\b|\bhr\b|human resources|paie"),
    ("marketing", r"marketing|communication|community|\bseo\b|digital|brand|contenu|content|media|graphi|design"),
    ("industry", r"ingenieur|engineer|maintenance|industriel|production|qualite|quality|logisti|supply|genie|mecanique|electrique|technicien|achats|procurement"),
]
_RX = [(name, re.compile(rx)) for name, rx in _FAMILIES]


def occupation_family(title: str) -> str | None:
    """First matching family for a job/CV title, or None when we cannot tell (such items are left out)."""
    t = fold(title or "")
    for name, rx in _RX:
        if rx.search(t):
            return name
    return None


def auc(pos: list[float], neg: list[float]) -> float:
    """P(score of a random relevant pair > score of a random irrelevant pair); ties count half."""
    if not pos or not neg:
        return float("nan")
    p, n = np.asarray(pos), np.asarray(neg)
    greater = (p[:, None] > n[None, :]).sum()
    ties = (p[:, None] == n[None, :]).sum()
    return float((greater + 0.5 * ties) / (len(p) * len(n)))


def youden_threshold(pos: list[float], neg: list[float]) -> float:
    """Cosine that best separates relevant from irrelevant (max TPR - FPR)."""
    cands = np.unique(np.concatenate([pos, neg]))
    p, n = np.asarray(pos), np.asarray(neg)
    best, best_j = float(cands[0]), -1.0
    for c in cands:
        j = float((p >= c).mean() - (n >= c).mean())
        if j > best_j:
            best, best_j = float(c), j
    return best


def recommend_bounds(pos: list[float], neg: list[float]) -> tuple[float, float]:
    """sem_low = 75th percentile of irrelevant pairs (below it: clearly unrelated -> 0),
    sem_high = 50th percentile of relevant pairs (above it: clearly related -> 1)."""
    low = float(np.percentile(neg, 75))
    high = float(np.percentile(pos, 50))
    if high <= low:
        high = low + 0.1
    return round(low, 3), round(high, 3)


def summarize(pos: list[float], neg: list[float]) -> dict:
    low, high = recommend_bounds(pos, neg)
    return {"pairs_relevant": len(pos), "pairs_irrelevant": len(neg), "auc": round(auc(pos, neg), 4),
            "mean_relevant": round(float(np.mean(pos)), 3), "mean_irrelevant": round(float(np.mean(neg)), 3),
            "sem_low": low, "sem_high": high, "best_cutoff": round(youden_threshold(pos, neg), 3)}
