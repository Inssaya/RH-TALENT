"""Features for the answer-quality model. The same function is used to train and to predict, so they cannot drift apart.

Per (question, target, answer):
- the answer's embedding (1024 numbers, from the configured embedding provider: bge-m3 in production)
- cosine(answer, question) and cosine(answer, target skill/requirement): is the answer about what was asked
- a few readable numbers: length, sentences, digits/percentages, first-person action verbs ("I built..."),
  skills mentioned, share of the target's words used, hedges ("basic", "never used"), copy of the question
"""
import re

import numpy as np

from ..ai.embeddings import cosine, embed_many
from ..ai.skills import taxonomy
from ..ai.textutil import fold, sentences, tokens

SIMPLE_NAMES = [
    "log_chars", "log_words", "n_sentences", "has_number", "has_percent", "first_person_actions", "we_vs_i",
    "skills_mentioned", "target_coverage", "hedges", "no_experience", "learning_only", "question_overlap",
    "unique_ratio", "outcome_words", "difficulty_words", "tool_like_tokens",
]
N_SIMPLE = len(SIMPLE_NAMES)

_ACTION = re.compile(
    r"\bi (?:(?!used to\b)\w+ed|built|wrote|led|ran|made|took|did|found|cut|grew|chose|taught|set up|held|won|sold|began|"
    r"brought|kept|drove|spent|shipped|taught)\b"
    r"|\bj ai (?!jamais|pas|aucun|entendu|un |une |des |beaucoup|toujours|aussi|eu |ete )\w+")
_WE = re.compile(r"\b(we|nous|our|notre|on a)\b")
_I = re.compile(r"\b(i|j ai|j'ai|je|my|mon|ma|mes)\b")
_HEDGE = re.compile(r"\b(basic|basics|a bit|a little|some knowledge|theory|heard|familiar|in principle|generally|"
                    r"notions|un peu|theorique|connais|principe|en general)\b")
_NO_EXP = re.compile(r"\b(no experience|never used|never worked|do not have|don t have|not worked|no direct|"
                     r"aucune experience|jamais utilise|pas d experience|je n ai pas)\b")
_LEARN = re.compile(r"\b(learn quickly|quick learner|willing to learn|eager|motivated|fast learner|"
                    r"apprends vite|motive|volontaire|envie d apprendre|pret a apprendre)\b")
_OUTCOME = re.compile(r"\b(result|resulted|reduced|increased|improved|saved|cut|grew|achieved|delivered|decreased|"
                      r"resultat|reduit|augmente|ameliore|economise|atteint|livre|diminue)\b")
_DIFFICULTY = re.compile(r"\b(difficult\w*|hardest|tricky|challeng\w*|problem\w*|issue\w*|bug\w*|bottleneck\w*|trade ?off\w*|"
                         r"root cause|struggl\w*|probleme\w*|defi\w*|goulot\w*|cause\w*|compliqu\w*|le plus dur|plus delicat\w*)\b")


def _norm(text: str) -> str:
    return fold(text or "").replace("’", "'").replace("'", " ")


def simple_features(question: str, target: str, answer: str) -> list[float]:
    a = answer or ""
    n = _norm(a)
    words = a.split()
    toks = tokens(a)
    tax = taxonomy()
    target_words = {t for t in tokens(target or "") if len(t) > 3}
    a_set = set(toks)
    q_set = {t for t in tokens(question or "") if len(t) > 3}
    sents = [s for s in sentences(a) if s.strip()]
    first, we = len(_I.findall(n)), len(_WE.findall(n))
    return [
        float(np.log1p(len(a))), float(np.log1p(len(words))), float(len(sents)),
        1.0 if re.search(r"\d", a) else 0.0, 1.0 if "%" in a else 0.0,
        float(min(4, len(_ACTION.findall(n)))), float((first + 1) / (first + we + 2)),
        float(min(6, len(tax.find_in_text(a)))),
        len(target_words & a_set) / len(target_words) if target_words else 0.0,
        float(min(3, len(_HEDGE.findall(n)))), 1.0 if _NO_EXP.search(n) else 0.0, 1.0 if _LEARN.search(n) else 0.0,
        len(q_set & a_set) / len(q_set) if q_set else 0.0,
        len(a_set) / len(toks) if toks else 0.0,
        float(min(3, len(_OUTCOME.findall(n)))), float(min(3, len(_DIFFICULTY.findall(n)))),
        float(min(8, sum(1 for w in words if len(w) > 2 and (w[0].isupper() or any(c.isdigit() for c in w))))),
    ]


def featurize(items: list[tuple[str, str, str]]) -> np.ndarray:
    """items: [(question, target, answer)] -> matrix (n, 1024 + 2 + N_SIMPLE)."""
    texts = sorted({t for q, tg, a in items for t in (q, tg or q, a)})
    vec = dict(zip(texts, embed_many(texts), strict=True))
    rows = []
    for q, tg, a in items:
        ev = vec[a]
        rows.append(list(ev) + [cosine(ev, vec[q]), cosine(ev, vec[tg or q])] + simple_features(q, tg, a))
    return np.asarray(rows, dtype=np.float32)
