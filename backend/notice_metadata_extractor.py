"""Conservative metadata extraction from selectable notice PDF text.

This module never publishes data. Extracted values are suggestions for admin review.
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
    r"(পরীক্ষার\s*তারিখ|পরীক্ষা\s+অনুষ্ঠিত|লিখিত\s+পরীক্ষা|মৌখিক\s+পরীক্ষা|"
    r"ভাইভা|exam\s*date|examination\s*will\s*be\s*held|written\s+exam|viva)",
    re.IGNORECASE,
)
_ORG_RE = re.compile(
    r"(অধিদপ্তর|মন্ত্রণালয়|মন্ত্রণালয়|বিভাগ|কমিশন|বোর্ড|কর্তৃপক্ষ|"
    r"Directorate|Ministry|Department|Commission|Board|Authority|Police)",
    re.IGNORECASE,
)
_TYPE_PATTERNS = (
    (NoticeType.ADMIT_CARD, r"(প্রবেশপত্র|প্রবেশ পত্র|admit\s*card)"),
    (NoticeType.SEAT_PLAN, r"(আসন\s*বিন্যাস|seat\s*plan)"),
    (NoticeType.RESULT, r"(ফলাফল|মেধা\s*তালিকা|উত্তীর্ণ|নির্বাচিত|result|selected\s*candidate)"),
    (NoticeType.AMENDMENT, r"(সংশোধনী|সংশোধিত|amendment|corrigendum)"),
    (NoticeType.EXAM_DATE, r"(পরীক্ষার\s*সময়সূচি|পরীক্ষার\s*তারিখ|পরীক্ষা\s+অনুষ্ঠিত|exam\s*schedule)"),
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
            # Numeric dates in notices are conventionally day-first; ambiguous
            # values are retained as day-first rather than silently guessed.
            day, month = first, second
        return date(year, month, day)
    except (ValueError, TypeError):
        return None


def _find_labeled_date(lines: list[str], label_pattern: re.Pattern[str]) -> tuple[Optional[date], Optional[str]]:
    for index, line in enumerate(lines):
        if label_pattern.search(line):
            for candidate in (line, lines[index + 1] if index + 1 < len(lines) else ""):
                parsed = _parse_date(candidate)
                if parsed:
                    return parsed, candidate
    return None, None


def extract_notice_metadata(text: str) -> NoticeMetadata:
    """Extract high-confidence hints only; absent/ambiguous values remain None."""
    lines = _clean_lines(text)

    title = next(
        (
            line for line in lines
            if 4 <= len(line) <= 180
            and not _ORG_RE.search(line)
            and not _DATE_LABEL_RE.search(line)
            and not _EXAM_LABEL_RE.search(line)
        ),
        None,
    )
    organization = next((line for line in lines if _ORG_RE.search(line) and len(line) <= 200), None)

    joined = "\n".join(lines)
    notice_type = NoticeType.OTHER
    classification_confidence = 0.0
    for candidate_type, pattern in _TYPE_PATTERNS:
        if re.search(pattern, joined, re.IGNORECASE):
            notice_type = candidate_type
            classification_confidence = 0.80
            break

    publication_date, publication_evidence = _find_labeled_date(lines, _DATE_LABEL_RE)
    exam_date, exam_evidence = _find_labeled_date(lines, _EXAM_LABEL_RE)

    return NoticeMetadata(
        title=title,
        organization=organization,
        notice_type=notice_type,
        publication_date=publication_date,
        exam_date=exam_date,
        title_confidence=0.55 if title else 0.0,
        organization_confidence=0.65 if organization else 0.0,
        classification_confidence=classification_confidence,
        date_evidence=exam_evidence or publication_evidence,
    )
