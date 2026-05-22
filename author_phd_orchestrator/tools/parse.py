from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher

MAX_COMPLETED_PHD_YEAR = datetime.now().year

PHD_DEGREE_RE = re.compile(
    r"\b(Ph\.?\s*D\.?|DPhil|Doctor of Philosophy|doctoral degree|doctorate|doctoral dissertation|PhD dissertation)\b",
    re.I,
)
PHD_STUDENT_RE = re.compile(
    r"\b(Ph\.?\s*D\.?|doctoral)\s+(candidate|student|researcher)\b|"
    r"\b(candidate|student)\b\s+(?:for|in)\s+(?:a\s+)?Ph\.?\s*D\.?",
    re.I,
)
NON_PHD_DEGREE_RE = re.compile(r"\b(JD|J\.D\.|LLM|LL\.M\.|MA|M\.A\.|MSc|M\.Sc\.|MBA|BA|B\.A\.)\b", re.I)
NEGATIVE_CONTEXT_RE = re.compile(
    r"\b(seminar|conference|workshop|course|teaching|students?|committee|advisor|supervis|"
    r"publication|working paper|article|journal|grant|award|fellowship|appointed|appointment|"
    r"joined|assistant professor|postdoc|visiting|lecture|speaker|program)\b",
    re.I,
)
STRONG_CONTEXT_RE = re.compile(
    r"\b(education|degrees?|academic background|terminal degree|earned|received|completed|"
    r"graduated|conferred|defended|thesis|dissertation)\b",
    re.I,
)
YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-3]\d)\b")
YEAR_RANGE_RE = re.compile(r"\b(19[5-9]\d|20[0-3]\d)\s*[-\u2013\u2014~]\s*(19[5-9]\d|20[0-3]\d)\b")


@dataclass(frozen=True)
class ParsedPhdEvidence:
    year: int
    excerpt: str
    score: float


def compact_text(value: object) -> str:
    return re.sub(r"\s+", " ", "" if value is None else str(value)).strip()


def normalize_name(value: object) -> str:
    text = compact_text(value).casefold()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def name_parts(name: str) -> tuple[str, str]:
    parts = normalize_name(name).split()
    if len(parts) < 2:
        return "", parts[0] if parts else ""
    return parts[0], parts[-1]


def name_similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, normalize_name(left), normalize_name(right)).ratio()


def text_identifies_author(text: str, title: str, author_name: str) -> bool:
    haystack = normalize_name(f"{title} {text[:12000]}")
    target = normalize_name(author_name)
    if not target:
        return False
    if target in haystack:
        return True
    first, last = name_parts(author_name)
    if not first or not last or last not in haystack:
        return False
    if len(first) == 1:
        return bool(re.search(rf"\b{re.escape(first)}\.?\s+{re.escape(last)}\b", haystack, re.I))
    return first in haystack


def excerpt_around(text: str, start: int, end: int, window: int = 220) -> str:
    return compact_text(text[max(0, start - window) : min(len(text), end + window)])


def _candidate_score(window: str, year: int, distance: int) -> float:
    score = 100.0 - min(distance / 8.0, 45.0)
    if STRONG_CONTEXT_RE.search(window):
        score += 45.0
    if re.search(r"\b(cv|curriculum vitae|vitae|profile|faculty|bio)\b", window, re.I):
        score += 15.0
    if NEGATIVE_CONTEXT_RE.search(window):
        score -= 90.0
    if PHD_STUDENT_RE.search(window):
        score -= 140.0
    if NON_PHD_DEGREE_RE.search(window) and not PHD_DEGREE_RE.search(window):
        score -= 100.0
    if year > MAX_COMPLETED_PHD_YEAR:
        score -= 200.0
    return score


def extract_phd_year(text: str) -> ParsedPhdEvidence | None:
    compact = compact_text(text)
    if not compact:
        return None

    candidates: list[ParsedPhdEvidence] = []
    for degree_match in PHD_DEGREE_RE.finditer(compact):
        left = max(0, degree_match.start() - 180)
        right = min(len(compact), degree_match.end() + 180)
        window = compact[left:right]
        if PHD_STUDENT_RE.search(window) and not STRONG_CONTEXT_RE.search(window):
            continue

        for range_match in YEAR_RANGE_RE.finditer(window):
            start_year = int(range_match.group(1))
            end_year = int(range_match.group(2))
            if start_year <= end_year <= start_year + 12:
                global_start = left + range_match.start()
                global_end = left + range_match.end()
                distance = min(abs(global_start - degree_match.start()), abs(global_end - degree_match.end()))
                score = _candidate_score(window, end_year, distance) + 20.0
                if score >= 55:
                    candidates.append(ParsedPhdEvidence(end_year, excerpt_around(compact, global_start, global_end), score))

        for year_match in YEAR_RE.finditer(window):
            year = int(year_match.group(1))
            global_start = left + year_match.start()
            global_end = left + year_match.end()
            distance = min(abs(global_start - degree_match.start()), abs(global_end - degree_match.end()))
            score = _candidate_score(window, year, distance)
            if score >= 55:
                candidates.append(ParsedPhdEvidence(year, excerpt_around(compact, global_start, global_end), score))

    terminal = re.search(r"\bterminal degree\s*:?\s*(19[5-9]\d|20[0-3]\d)\b", compact, re.I)
    if terminal:
        year = int(terminal.group(1))
        if year <= MAX_COMPLETED_PHD_YEAR:
            candidates.append(ParsedPhdEvidence(year, excerpt_around(compact, terminal.start(), terminal.end()), 180.0))

    if not candidates:
        return None
    return max(candidates, key=lambda item: (item.score, item.year))


def detect_current_phd_student(text: str) -> tuple[bool, str]:
    compact = compact_text(text)
    if extract_phd_year(compact):
        return False, ""
    match = PHD_STUDENT_RE.search(compact)
    if not match:
        return False, ""
    window = excerpt_around(compact, match.start(), match.end())
    if re.search(r"\b(supervis|advisor|committee|students|course|teaching)\b", window, re.I):
        return False, ""
    return True, window


def classify_text(text: str, title: str, author_name: str, url: str = "", base_confidence: float = 0.75) -> dict | None:
    if not text_identifies_author(text, title, author_name):
        return None
    parsed = extract_phd_year(text)
    if parsed:
        return {
            "status": "classified",
            "method": "deterministic_phd_year",
            "phd_year": parsed.year,
            "is_current_phd_student": False,
            "confidence": min(0.99, max(base_confidence, parsed.score / 200.0)),
            "source_url": url,
            "source_title": title,
            "excerpt": parsed.excerpt,
            "reason": "Source text contains same-person PhD/doctoral degree-year evidence.",
        }
    is_student, excerpt = detect_current_phd_student(text)
    if is_student:
        return {
            "status": "classified",
            "method": "deterministic_current_phd_student",
            "phd_year": None,
            "is_current_phd_student": True,
            "confidence": max(base_confidence - 0.05, 0.65),
            "source_url": url,
            "source_title": title,
            "excerpt": excerpt,
            "reason": "Source text describes the author as a current PhD/doctoral student or candidate.",
        }
    return None

