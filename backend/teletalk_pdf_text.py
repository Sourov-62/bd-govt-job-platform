"""Extract searchable text from already validated Teletalk PDF bytes."""
from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader

from teletalk_pdf import ValidatedTeletalkPDF

MAX_PAGES = 60
MAX_EXTRACTED_CHARS = 100_000


class TeletalkPDFExtractionError(RuntimeError):
    """Raised when a validated PDF cannot be parsed safely."""


@dataclass(frozen=True)
class ExtractedTeletalkText:
    page_count: int
    pages_with_text: int
    text: str
    is_likely_scanned: bool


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
            # Do not add page labels for pages with no selectable text.
            # This keeps image-only/blank PDFs represented by an empty string.
            if not page_text:
                continue
            remaining = MAX_EXTRACTED_CHARS - total_chars
            if remaining <= 0:
                break
            page_text = page_text[:remaining]
            extracted_pages.append(f"[Page {page_number}]\n{page_text}")
            total_chars += len(page_text)

        text = "\n\n".join(extracted_pages)
        return ExtractedTeletalkText(
            page_count=page_count,
            pages_with_text=pages_with_text,
            text=text,
            is_likely_scanned=(page_count > 0 and pages_with_text == 0),
        )
    except TeletalkPDFExtractionError:
        raise
    except Exception as exc:
        raise TeletalkPDFExtractionError("Could not parse the validated PDF.") from exc
