"""Gap-driven interview: which questions to ask, derived from what the CV did NOT prove.

The CV score already knows where the evidence is thin: requirements judged partial/absent, required skills listed
without context (or missing), unknown years of experience. Those gaps become ~9 questions; 2 shared questions are
added for comparability. Questions are generated from the JOB side only (gap labels), so no candidate data is sent
to the LLM here. Without an LLM key the same gaps are turned into questions with fixed templates.
"""
from .llm import complete_json
from .textutil import fold

PROMPT_VERSION = "interview_gen_v1"
MAX_GAP_QUESTIONS = 9

SHARED = {
    "en": ["Tell us about a challenging problem you solved at work or in a project. What was the situation, what did "
           "you do yourself, and what was the result?",
           "Why does this role interest you, and what would you focus on during your first 30 days?"],
    "fr": ["Parlez-nous d'un problème difficile que vous avez résolu au travail ou dans un projet. Quelle était la "
           "situation, qu'avez-vous fait personnellement et quel a été le résultat ?",
           "Pourquoi ce poste vous intéresse-t-il et sur quoi vous concentreriez-vous pendant vos 30 premiers jours ?"],
}
TEMPLATES = {
    "en": {"requirement": "The role requires: \"{label}\". Describe a concrete situation where you did this: what you "
                          "did yourself, the tools you used and the result.",
           "skill": "How have you used {label}? Describe a specific project, what you built or solved with it, and one "
                    "difficulty you ran into.",
           "experience": "Walk us through your most relevant work experience for this role: what you did, for how "
                         "long, and what you achieved."},
    "fr": {"requirement": "Le poste exige : « {label} ». Décrivez une situation concrète où vous l'avez fait : ce que "
                          "vous avez fait vous-même, les outils utilisés et le résultat.",
           "skill": "Comment avez-vous utilisé {label} ? Décrivez un projet précis, ce que vous avez construit ou "
                    "résolu avec, et une difficulté rencontrée.",
           "experience": "Présentez votre expérience la plus pertinente pour ce poste : ce que vous avez fait, "
                         "pendant combien de temps et ce que vous avez accompli."},
}


def extract_gaps(detail: dict, flags: list[str] | None = None, limit: int = MAX_GAP_QUESTIONS) -> list[dict]:
    """Ranked gaps from a CV score `detail`. Each: {type, id, label, cv_state: listed|missing, priority}."""
    gaps: list[dict] = []
    for r in detail.get("requirements") or []:
        if r["status"] == "satisfied":
            continue
        gaps.append({"type": "requirement", "id": str(r["id"]), "label": r["text"],
                     "cv_state": "listed" if r["status"] == "partial" else "missing",
                     "priority": 0 if r.get("knockout") else 2})
    for r in detail.get("skills") or []:
        if r["match"] >= 1.0:
            continue
        gaps.append({"type": "skill", "id": r.get("id") or r["label"], "label": r["label"],
                     "cv_state": "listed" if r["how"] == "no_context" else "missing",
                     "priority": 1 if r["kind"] == "required" else 3})
    if "experience_unknown" in (flags or []):
        gaps.append({"type": "experience", "id": "experience", "label": "relevant work experience",
                     "cv_state": "missing", "priority": 1})
    # most important first; within a level, what the CV does not show at all before what is merely listed
    gaps.sort(key=lambda g: (g["priority"], 0 if g["cv_state"] == "missing" else 1))
    return gaps[:limit]


def _llm_texts(job_title: str, gaps: list[dict], lang: str, org_id=None) -> dict[int, str]:
    system = ("You write interview questions for a recruiter. For each numbered topic write ONE open question, in "
              f"{'French' if lang == 'fr' else 'English'}, that asks the candidate for a concrete experience (what they did "
              "themselves, tools, result). 20 to 60 words, no yes/no questions, nothing about age, family, origin or health. "
              'Return JSON: {"questions": [{"n": 1, "text": "..."}]}')
    topics = "\n".join(f"{i + 1}. [{g['type']}] {g['label']}" for i, g in enumerate(gaps))
    data = complete_json("interview_generate", PROMPT_VERSION, system, f"Job title: {job_title}\nTopics:\n{topics}", org_id)
    out: dict[int, str] = {}
    for q in (data or {}).get("questions") or []:
        try:
            n, text = int(q["n"]) - 1, str(q["text"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= n < len(gaps) and 20 <= len(text) <= 600:
            # a weak model can drift off topic: the question must name something from its topic label
            words = [w for w in fold(gaps[n]["label"]).split() if len(w) >= 4] or [fold(gaps[n]["label"])]
            if any(w in fold(text) for w in words) and "?" in text:
                out[n] = text
    return out


def build_questions(job_title: str, detail: dict, flags: list[str], lang: str, org_id=None) -> tuple[list[dict], str]:
    """-> (questions, source). Each question: {kind, target_type, target_id, target_label, cv_state, text}."""
    lang = lang if lang in SHARED else "en"
    gaps = extract_gaps(detail, flags)
    llm = _llm_texts(job_title, gaps, lang, org_id) if gaps else {}
    questions = []
    for i, g in enumerate(gaps):
        text = llm.get(i) or TEMPLATES[lang][g["type"]].format(label=g["label"])
        questions.append({"kind": "gap", "target_type": g["type"], "target_id": g["id"], "target_label": g["label"][:300],
                          "cv_state": g["cv_state"], "text": text})
    for text in SHARED[lang]:
        questions.append({"kind": "shared", "target_type": "", "target_id": "", "target_label": "", "cv_state": "",
                          "text": text})
    return questions, ("llm" if llm else "template")
