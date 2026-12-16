"""Extract searchable text and diagnose likely PDF text-encoding problems."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader

from teletalk_pdf import ValidatedTeletalkPDF

MAX_PAGES = 60
MAX_EXTRACTED_CHARS = 100_000
_BANGLA_START = 0x0980
_BANGLA_END = 0x09FF
_REPLACEMENT = "\uFFFD"


class TeletalkPDFExtractionError(RuntimeError):
    """Raised when a validated PDF cannot be parsed safely."""


@dataclass(frozen=True)
class ExtractedTeletalkText:
    page_count: int
    pages_with_text: int
    text: str
    is_likely_scanned: bool
    text_quality: str
    bangla_char_count: int
    replacement_char_count: int
    suspicious_char_ratio: float


def _diagnose_text(text: str) -> tuple[str, int, int, float]:
    """Classify text conservatively; this is a heuristic, not proof of corruption."""
    if not text.strip():
        return "empty", 0, 0, 0.0

    bangla_count = sum(_BANGLA_START <= ord(char) <= _BANGLA_END for char in text)
    replacement_count = text.count(_REPLACEMENT)
    visible = [char for char in text if not char.isspace()]
    suspicious_count = sum(
        char == _REPLACEMENT
        or unicodedata.category(char) in {"Cc", "Cs", "Co"}
        for char in visible
    )
    suspicious_ratio = suspicious_count / max(len(visible), 1)

    # Garbled Bangla PDFs often become Latin letters mixed with unusually dense
    # punctuation. Do not label ordinary English text as corrupted on that basis.
    punctuation_count = sum(
        not char.isalnum() and char not in " .,:;!?()[]{}'\\"-/&%+"
        for char in visible
    )
    unusual_ratio = punctuation_count / max(len(visible), 1)

    if bangla_count:
        quality = "bangla_detected"
    elif replacement_count or suspicious_ratio >= 0.02:
        quality = "suspect_encoding"
    elif sum(char.isalpha() for char in text) >= 8 and unusual_ratio >= 0.18:
        quality = "suspect_encoding"
    else:
        quality = "latin_or_other"

    return quality, bangla_count, replacement_count, round(max(suspicious_ratio, unusual_ratio), 4)


def extract_teletalk_pdf_text(pdf: ValidatedTeletalkPDF) -> ExtractedTeletalkText:
    """Extract text in memory; scanned-image OCR is intentionally not attempted."""
    try:
        reader = PdfReader(BytesIO(pdf.content), strict=False)
        if reader.is_encrypted:
            try:
                if reader.decrypt("") == 0:
                    raise TeletalkPDFExtractionError("PDF is encrypted and has no empty-password access.")
            except Exception as exc:
                if isinstance(exc, TeletalkPDFExtractionError):
                    raise
                raise TeletalkPDFExtractionError("Unable to open encrypted PDF.") from exc

        page_count = len(reader.pages)
        if page_count > MAX_PAGES:
            raise TeletalkPDFExtractionError(
                f"PDF has {page_count} pages; extraction limit is {MAX_PAGES}."
            )

        extracted_pages: list[str] = []
        pages_with_text = 0
        total_chars = 0
        for page_number, page in enumerate(reader.pages, start=1):
            try:
                page_text = page.extract_text() or ""
            except Exception as exc:
                raise TeletalkPDFExtractionError(
                    f"Text extraction failed on page {page_number}."
                ) from exc
            page_text = page_text.strip()
            if page_text:
                pages_with_text += 1
            if not page_text:
                continue
            remaining = MAX_EXTRACTED_CHARS - total_chars
            if remaining <= 0:
                break
            page_text = page_text[:remaining]
            extracted_pages.append(f"[Page {page_number}]\\n{page_text}")
            total_chars += len(page_text)

        text = "\\n\\n".join(extracted_pages)
        quality, bangla_count, replacement_count, suspicious_ratio = _diagnose_text(text)
        return ExtractedTeletalkText(
            page_count=page_count,
            pages_with_text=pages_with_text,
            text=text,
            is_likely_scanned=(page_count > 0 and pages_with_text == 0),
            text_quality=quality,
            bangla_char_count=bangla_count,
            replacement_char_count=replacement_count,
            suspicious_char_ratio=suspicious_ratio,
        )
    except TeletalkPDFExtractionError:
        raise
    except Exception as exc:
        raise TeletalkPDFExtractionError("Could not parse the validated PDF.") from exc
