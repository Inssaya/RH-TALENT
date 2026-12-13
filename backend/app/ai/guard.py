"""Defences for untrusted documents: prompt-injection detection and personal-data redaction.

The ranking never depends on free LLM text: the model only extracts facts whose evidence is
verified against the CV, and the score is computed by a deterministic formula."""
import re

from .textutil import fold

_INJECTION = [
    r"ignore (all |any |the )?(previous|prior|above) (instructions|prompts?)",
    r"disregard (all |the )?(previous|prior|above)",
    r"ignore[rz]? (toutes )?les instructions",
    r"oublie[rz]? (toutes )?les instructions",
    r"you are now", r"tu es maintenant", r"system prompt", r"as an ai",
    r"(rank|score|rate|classe[rz]?|note[rz]?) (this|me|ce|cette|moi)[^.\n]{0,40}(first|highest|top|premier|100|maximum|best)",
    r"(give|attribue[rz]?|donne[rz]?)[^.\n]{0,30}(maximum|highest|meilleure?|100)[^.\n]{0,20}(score|note|rating)",
    r"this candidate (is|must be) (the )?(best|perfect|ideal|hired|selected)",
    r"ce candidat (est|doit etre) (le )?(meilleur|parfait|ideal|retenu)",
    r"تجاهل (جميع )?التعليمات",
    r"</?(cv_document|system|instructions?)>",
]
_RX = re.compile("|".join(f"(?:{p})" for p in _INJECTION))
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+|00)?\d[\d\s().-]{7,16}\d(?!\d)")
_URL = re.compile(r"https?://\S+|www\.\S+|linkedin\.com/\S+")

# Demographics: README promises these "never enter the score and are removed before any provider
# call" alongside name/e-mail/phone. False positives here are much safer than false negatives (this
# is a privacy feature), so these are deliberately a bit aggressive.
_DOB = re.compile(
    r"(?i)\b(?:date de naissance|n[ée]\(?e?\)?\s+le|né le|née le|date of birth|d\.?o\.?b\.?|born on|تاريخ الميلاد)"
    r"\s*[:\-]?\s*[^\n,.;]{0,40}"
    r"|\b\d{1,2}[/.\-]\d{1,2}[/.\-](?:19|20)\d{2}\b"  # DD/MM/YYYY, DD.MM.YYYY, DD-MM-YYYY
    # "32 ans" / "32 years old" / "32 yo" -- but not "3 ans d'experience" (years of experience,
    # extremely common on FR CVs and not an age/DOB mention).
    r"|\b\d{1,2}\s*(?:ans|years?\s*old|yo)\b(?!\s*d['’]exp[ée]rience|\s*d['’]anciennet[ée]|"
    r"\s*of\s+experience|\s*exp[ée]rience)"
)
_NATIONALITY = re.compile(
    r"(?i)\b(?:nationalit[ée]\s*[:\-]?\s*\S+|nationality\s*[:\-]?\s*\S+|الجنسية\s*[:\-]?\s*\S+)"
    r"|\b(?:marocain[e]?|moroccan|tunisien[ne]?|tunisian|alg[ée]rien[ne]?|algerian|fran[çc]ais[e]?|french|"
    r"espagnol[e]?|spanish|italien[ne]?|italian|belge|belgian|canadien[ne]?|canadian|américain[e]?|american|"
    r"مغربي[ةه]?|تونسي[ةه]?|جزائري[ةه]?)\b"
)
_MARITAL = re.compile(
    r"(?i)\b(?:[ée]tat civil|marital status|الحالة الاجتماعية)\s*[:\-]?\s*\S+"
    r"|\b(?:c[ée]libataire|mari[ée]e?|divorc[ée]e?|veuf|veuve|single|married|divorced|widow(?:ed|er)?|"
    r"أعزب|عزباء|متزوج[ةه]?|مطلق[ةه]?|أرمل[ةه]?)\b"
)
_ID_NUMBER = re.compile(
    r"(?i)\b[A-Za-z]{1,2}\d{5,6}\b"  # Moroccan CIN format, e.g. AB123456 / A123456
    r"|(?i:\b(?:num[ée]ro de )?c\.?i\.?n\.?\s*[:\-]?\s*\S+)"
    r"|(?i:\b(?:national id|id number|identity card)\s*[:\-]?\s*\S+)"
    r"|رقم البطاقة الوطنية\s*[:\-]?\s*\S+"
)


def scan_injection(text: str) -> tuple[str, list[str]]:
    """Return (text without suspicious lines, list of removed lines)."""
    kept, removed = [], []
    for line in text.splitlines():
        if _RX.search(fold(line)):
            removed.append(line.strip()[:200])
        else:
            kept.append(line)
    return "\n".join(kept), removed


def redact_pii(text: str, name: str = "") -> str:
    """Pseudonymise before any provider call: contact details, demographics and the candidate's
    name. Per README: "Name, e-mail, phone and demographics never enter the score and are removed
    before any provider call"."""
    text = _EMAIL.sub("[EMAIL]", text)
    text = _URL.sub("[URL]", text)
    # DOB/nationality/marital-status/ID before phone: dates like "15-03-1990" or ID-like digit runs
    # would otherwise be swallowed by the broader phone-number pattern first.
    text = _DOB.sub("[DOB]", text)
    text = _NATIONALITY.sub("[NATIONALITY]", text)
    text = _MARITAL.sub("[MARITAL_STATUS]", text)
    text = _ID_NUMBER.sub("[ID_NUMBER]", text)
    text = _PHONE.sub("[PHONE]", text)
    for part in [p for p in re.split(r"\s+", name.strip()) if len(p) > 2]:
        text = re.sub(rf"(?i)\b{re.escape(part)}\b", "[NAME]", text)
    return text
