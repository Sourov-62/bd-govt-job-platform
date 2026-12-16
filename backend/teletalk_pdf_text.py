"""Extract searchable text and diagnose likely PDF text-encoding problems."""
from __future__ import annotations

import logging
import os
import unicodedata
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader

from teletalk_pdf import ValidatedTeletalkPDF

MAX_PAGES = 60
MAX_EXTRACTED_CHARS = 100_000
MAX_OCR_PAGES = 20
_BANGLA_START = 0x0980
_BANGLA_END = 0x09FF
_REPLACEMENT = "\uFFFD"
logger = logging.getLogger(__name__)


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
    ocr_status: str = "not_attempted"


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
    symbol_count = sum(
        unicodedata.category(char) in {"So", "Sk", "Sm"}
        for char in visible
    )
    unusual_ratio = symbol_count / max(len(visible), 1)

    if bangla_count:
        quality = "bangla_detected"
    elif replacement_count or suspicious_ratio >= 0.02:
        quality = "suspect_encoding"
    elif sum(char.isalpha() for char in text) >= 8 and unusual_ratio >= 0.18:
        quality = "suspect_encoding"
    else:
        quality = "latin_or_other"

    return quality, bangla_count, replacement_count, round(max(suspicious_ratio, unusual_ratio), 4)


def _run_bengali_ocr(pdf_bytes: bytes) -> tuple[str, str]:
    """Run optional Bengali+English OCR. Returns text and a safe status string."""
    try:
        import fitz
        import pytesseract
        from PIL import Image
    except ImportError:
        return "", "unavailable"

    tesseract_cmd = os.getenv("TESSERACT_CMD")
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    try:
        languages = pytesseract.get_languages(config="")
        if "ben" not in languages or "eng" not in languages:
            return "", "language_data_missing"

        document = fitz.open(stream=pdf_bytes, filetype="pdf")
        if document.page_count > MAX_OCR_PAGES:
            return "", "page_limit_exceeded"

        pages: list[str] = []
        total_chars = 0
        for page_number in range(document.page_count):
            page = document.load_page(page_number)
            pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            image = Image.open(BytesIO(pixmap.tobytes("png")))
            page_text = pytesseract.image_to_string(
                image,
                lang="ben+eng",
                config="--psm 6",
                timeout=30,
            ).strip()
            if page_text:
                remaining = MAX_EXTRACTED_CHARS - total_chars
                if remaining <= 0:
                    break
                page_text = page_text[:remaining]
                pages.append(f"[Page {page_number + 1}]\n{page_text}")
                total_chars += len(page_text)
        document.close()
        return "\n\n".join(pages), "completed"
    except Exception as exc:
        logger.warning("Bengali OCR was unavailable or failed: %s", exc)
        return "", "failed"


def extract_teletalk_pdf_text(pdf: ValidatedTeletalkPDF) -> ExtractedTeletalkText:
    """Extract text, then use Bengali OCR only if selectable text has no Bangla."""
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
            extracted_pages.append(f"[Page {page_number}]\n{page_text}")
            total_chars += len(page_text)

        text = "\n\n".join(extracted_pages)
        quality, bangla_count, replacement_count, suspicious_ratio = _diagnose_text(text)
        ocr_status = "not_needed" if bangla_count else "not_attempted"

        if not bangla_count:
            ocr_text, ocr_status = _run_bengali_ocr(pdf.content)
            ocr_quality, ocr_bangla_count, ocr_replacement_count, ocr_ratio = _diagnose_text(ocr_text)
            if ocr_bangla_count:
                text = ocr_text
                quality = ocr_quality
                bangla_count = ocr_bangla_count
                replacement_count = ocr_replacement_count
                suspicious_ratio = ocr_ratio
                logger.info("Bengali OCR supplied text because the PDF text layer had no Bangla.")

        return ExtractedTeletalkText(
            page_count=page_count,
            pages_with_text=pages_with_text,
            text=text,
            is_likely_scanned=(page_count > 0 and pages_with_text == 0),
            text_quality=quality,
            bangla_char_count=bangla_count,
            replacement_char_count=replacement_count,
            suspicious_char_ratio=suspicious_ratio,
            ocr_status=ocr_status,
        )
    except TeletalkPDFExtractionError:
        raise
    except Exception as exc:
        raise TeletalkPDFExtractionError("Could not parse the validated PDF.") from exc
