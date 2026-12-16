"""Conservative metadata extraction from selectable notice PDF text.

Extracted values are suggestions for admin review, never publication-ready facts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Optional

from models.notice import NoticeType


_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_DATE_RE = re.compile(
    r"(?<!\d)(\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{4}-\d{1,2}-\d{1,2})(?!\d)"
)
_DATE_LABEL_RE = re.compile(
    r"(প্রকাশের\s*তারিখ|প্রকাশিত|তারিখ|date\s*of\s*publication|published\s*on|date)",
    re.IGNORECASE,
)
_EXAM_LABEL_RE = re.compile(
    r"(পরীক্ষার\s*তারিখ|পরীক্ষা\s+অনুষ্ঠিত|মৌখিক\s+পরীক্ষা|"
    r"ভাইভা|exam\s*date|examination\s*will\s*be\s*held|written\s+exam|viva)",
    re.IGNORECASE,
)
_ORG_RE = re.compile(
    r"(অধিদপ্তর|মন্ত্রণালয়|মন্ত্রণালয়|বিভাগ|কমিশন|বোর্ড|কর্তৃপক্ষ|"
    r"Directorate|Ministry|Department|Commission|Board|Authority|Police)",
    re.IGNORECASE,
)
_HEADER_RE = re.compile(
    r"^(গণপ্রজাতন্ত্রী বাংলাদেশ সরকার|Government of the People's Republic of Bangladesh|"
    r"বাংলাদেশ সরকার|সরকারি প্রজ্ঞাপন)$",
    re.IGNORECASE,
)
_BODY_CUE_RE = re.compile(
    r"(এতদ্বারা|সংশ্লিষ্ট সকল|অবগতির জন্য|জানানো যাচ্ছে|নির্দেশক্রমে|"
    r"প্রয়োজনীয় ব্যবস্থা|প্রার্থীদের|কর্তৃপক্ষের সিদ্ধান্ত|hereby|concerned)",
    re.IGNORECASE,
)
_TYPE_PATTERNS = (
    (NoticeType.ADMIT_CARD, re.compile(r"(প্রবেশপত্র|প্রবেশ\s*পত্র|admit\s*card)", re.IGNORECASE)),
    (NoticeType.SEAT_PLAN, re.compile(r"(আসন\s*বিন্যাস|seat\s*plan)", re.IGNORECASE)),
    (NoticeType.RESULT, re.compile(r"(ফলাফল|মেধা\s*তালিকা|উত্তীর্ণ|নির্বাচিত|result|selected\s*candidate)", re.IGNORECASE)),
    (NoticeType.AMENDMENT, re.compile(r"(সংশোধনী|সংশোধিত|amendment|corrigendum)", re.IGNORECASE)),
    (NoticeType.EXAM_DATE, re.compile(r"(পরীক্ষার\s*সময়সূচি|পরীক্ষার\s*সময়সূচি|পরীক্ষার\s*তারিখ|পরীক্ষা\s+অনুষ্ঠিত|exam\s*schedule)", re.IGNORECASE)),
)


@dataclass(frozen=True)
class NoticeMetadata:
    title: Optional[str]
    organization: Optional[str]
    notice_type: NoticeType
    publication_date: Optional[date]
    exam_date: Optional[date]
    title_confidence: float
    organization_confidence: float
    classification_confidence: float
    date_evidence: Optional[str]


def _clean_lines(text: str) -> list[str]:
    lines = []
    for raw in text.translate(_BN_DIGITS).splitlines():
        line = re.sub(r"^\s*\[Page\s+\d+\]\s*", "", raw, flags=re.IGNORECASE).strip()
        line = re.sub(r"\s+", " ", line)
        if not line or line.lower() == "camscanner" or line.startswith(("http://", "https://")):
            continue
        lines.append(line)
    return lines


def _is_usable_heading(line: str) -> bool:
    if not 8 <= len(line) <= 150:
        return False
    if _HEADER_RE.search(line) or _ORG_RE.search(line) or _DATE_LABEL_RE.search(line):
        return False
    if _DATE_RE.search(line) or _BODY_CUE_RE.search(line):
        return False
    # Reject lines dominated by Latin OCR noise or digits.
    bengali = len(re.findall(r"[\u0980-\u09FF]", line))
    letters = len(re.findall(r"[A-Za-z\u0980-\u09FF]", line))
    digits = len(re.findall(r"\d", line))
    if letters == 0 or bengali / letters < 0.30 or digits > len(line) * 0.35:
        return False
    return True


def _extract_title(lines: list[str]) -> tuple[Optional[str], float]:
    # Notice headings are usually near the beginning. Do not select arbitrary
    # body text from later pages when the heading is unclear.
    for line in lines[:18]:
        if _is_usable_heading(line):
            return line, 0.60
    return None, 0.0


def _extract_organization(lines: list[str]) -> tuple[Optional[str], float]:
    candidates = []
    for index, line in enumerate(lines[:25]):
        if len(line) > 110 or not _ORG_RE.search(line):
            continue
        if _BODY_CUE_RE.search(line):
            continue
        bengali = len(re.findall(r"[\u0980-\u09FF]", line))
        if bengali < 4:
            continue
        # Prefer concise institutional headings near the top of the document.
        score = 2.0 + min(bengali, 35) / 35 - index * 0.035 - len(line) / 500
        candidates.append((score, line))
    if not candidates:
        return None, 0.0
    candidates.sort(reverse=True)
    best_score, best_line = candidates[0]
    if len(candidates) > 1 and best_score - candidates[1][0] < 0.08:
        return None, 0.0
    return best_line, min(0.85, 0.55 + best_score * 0.10)


def _parse_date(value: str) -> Optional[date]:
    value = value.strip()
    match = _DATE_RE.search(value)
    if not match:
        return None
    token = match.group(1)
    try:
        if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", token):
            year, month, day = map(int, token.split("-"))
        else:
            first, second, year = map(int, re.split(r"[/-]", token))
            day, month = first, second
        return date(year, month, day)
    except (ValueError, TypeError):
        return None


def _find_labeled_date(
    lines: list[str], label_pattern: re.Pattern[str]
) -> tuple[Optional[date], Optional[str]]:
    for index, line in enumerate(lines):
        if label_pattern.search(line):
            candidates = [line]
            if index + 1 < len(lines):
                candidates.append(lines[index + 1])
            for candidate in candidates:
                parsed = _parse_date(candidate)
                if parsed:
                    return parsed, candidate
    return None, None


def _classify_notice(lines: list[str]) -> tuple[NoticeType, float]:
    # Restrict classification to the opening section to reduce false matches
    # from quoted history, footers, or unrelated text later in a PDF.
    opening_text = "\n".join(lines[:25])
    matches = [
        (notice_type, pattern.search(opening_text))
        for notice_type, pattern in _TYPE_PATTERNS
    ]
    found = [(kind, match.start()) for kind, match in matches if match]
    if not found:
        return NoticeType.OTHER, 0.0
    if len(found) > 1:
        return NoticeType.OTHER, 0.35
    return found[0][0], 0.80


def extract_notice_metadata(text: str) -> NoticeMetadata:
    """Extract cautious hints; uncertain or absent values remain None/OTHER."""
    lines = _clean_lines(text)
    title, title_confidence = _extract_title(lines)
    organization, organization_confidence = _extract_organization(lines)
    notice_type, classification_confidence = _classify_notice(lines)
    publication_date, publication_evidence = _find_labeled_date(lines, _DATE_LABEL_RE)
    exam_date, exam_evidence = _find_labeled_date(lines, _EXAM_LABEL_RE)

    return NoticeMetadata(
        title=title,
        organization=organization,
        notice_type=notice_type,
        publication_date=publication_date,
        exam_date=exam_date,
        title_confidence=title_confidence,
        organization_confidence=organization_confidence,
        classification_confidence=classification_confidence,
        date_evidence=exam_evidence or publication_evidence,
    )
