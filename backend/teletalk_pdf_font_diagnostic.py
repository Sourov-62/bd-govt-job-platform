"""Read-only diagnostics for fonts and encodings in Teletalk notice PDFs.

This module reports PDF font metadata only. It does not modify PDFs, convert
legacy Bangla encodings, perform OCR, write files, or publish metadata.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from io import BytesIO
from typing import Any

from fontTools.ttLib import TTFont

from teletalk_pdf import ValidatedTeletalkPDF
from teletalk_pdf_text import MAX_PAGES


MAX_EMBEDDED_FONT_BYTES = 5 * 1024 * 1024
MAX_FONT_NAME_RECORDS = 12


class TeletalkPDFFontDiagnosticError(RuntimeError):
    """Raised when a validated PDF cannot be inspected safely."""


@dataclass(frozen=True)
class PDFFontInfo:
    page_number: int
    resource_name: str
    base_font: str | None
    subtype: str | None
    encoding: str | None
    base_encoding: str | None
    differences_count: int
    has_to_unicode_map: bool
    embedded_font_kind: str | None
    embedded_font_bytes: int
    embedded_font_names: tuple[str, ...]
    embedded_cmap_codepoints: int | None
    inspection_note: str | None


@dataclass(frozen=True)
class PDFFontDiagnostic:
    page_count: int
    fonts: tuple[PDFFontInfo, ...]
    pages_without_font_resources: tuple[int, ...]
    notes: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "page_count": self.page_count,
            "font_count": len(self.fonts),
            "fonts": [asdict(font) for font in self.fonts],
            "pages_without_font_resources": list(self.pages_without_font_resources),
            "notes": list(self.notes),
        }


def _resolve(value: Any) -> Any:
    return value.get_object() if hasattr(value, "get_object") else value


def _pdf_name(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return str(_resolve(value))
    except Exception:
        return None


def _inspect_embedded_font(descriptor: Any) -> tuple[str | None, int, tuple[str, ...], int | None, str | None]:
    descriptor = _resolve(descriptor)
    if descriptor is None:
        return None, 0, (), None, None

    for key in ("/FontFile", "/FontFile2", "/FontFile3"):
        stream = _resolve(descriptor.get(key)) if hasattr(descriptor, "get") else None
        if stream is None:
            continue
        try:
            data = stream.get_data()
            size = len(data)
            if size > MAX_EMBEDDED_FONT_BYTES:
                return key, size, (), None, "embedded font exceeds inspection size limit"
            font = TTFont(BytesIO(data), lazy=True)
            names: list[str] = []
            if "name" in font:
                for record in font["name"].names[:MAX_FONT_NAME_RECORDS]:
                    try:
                        value = record.toUnicode().strip()
                    except Exception:
                        continue
                    if value and value not in names:
                        names.append(value)
            cmap_count = None
            if "cmap" in font:
                codepoints: set[int] = set()
                for table in font["cmap"].tables:
                    codepoints.update(table.cmap.keys())
                cmap_count = len(codepoints)
            font.close()
            return key, size, tuple(names), cmap_count, None
        except Exception as exc:
            return key, 0, (), None, f"embedded font inspection failed: {type(exc).__name__}"
    return None, 0, (), None, None


def diagnose_teletalk_pdf_fonts(pdf: ValidatedTeletalkPDF) -> PDFFontDiagnostic:
    """Inspect page font dictionaries and embedded font metadata in memory."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(pdf.content), strict=False)
        if reader.is_encrypted:
            try:
                if reader.decrypt("") == 0:
                    raise TeletalkPDFFontDiagnosticError("PDF is encrypted and has no empty-password access.")
            except TeletalkPDFFontDiagnosticError:
                raise
            except Exception as exc:
                raise TeletalkPDFFontDiagnosticError("Unable to open encrypted PDF.") from exc

        page_count = len(reader.pages)
        if page_count > MAX_PAGES:
            raise TeletalkPDFFontDiagnosticError(
                f"PDF has {page_count} pages; diagnostic limit is {MAX_PAGES}."
            )

        results: list[PDFFontInfo] = []
        pages_without_fonts: list[int] = []
        notes: list[str] = []

        for page_number, page in enumerate(reader.pages, start=1):
            resources = _resolve(page.get("/Resources"))
            font_resources = _resolve(resources.get("/Font")) if resources is not None else None
            if not font_resources:
                pages_without_fonts.append(page_number)
                continue

            for resource_name, raw_font in font_resources.items():
                font = _resolve(raw_font)
                if font is None:
                    continue
                base_font = _pdf_name(font.get("/BaseFont"))
                subtype = _pdf_name(font.get("/Subtype"))
                encoding_obj = _resolve(font.get("/Encoding"))
                encoding = _pdf_name(encoding_obj) if not hasattr(encoding_obj, "get") else "dictionary"
                base_encoding = None
                differences_count = 0
                if hasattr(encoding_obj, "get"):
                    base_encoding = _pdf_name(encoding_obj.get("/BaseEncoding"))
                    differences = _resolve(encoding_obj.get("/Differences"))
                    if isinstance(differences, (list, tuple)):
                        differences_count = sum(1 for item in differences if isinstance(item, int))

                to_unicode = _resolve(font.get("/ToUnicode")) is not None
                descriptor = _resolve(font.get("/FontDescriptor"))
                if descriptor is None:
                    descendants = _resolve(font.get("/DescendantFonts"))
                    if descendants:
                        descendant = _resolve(descendants[0])
                        descriptor = _resolve(descendant.get("/FontDescriptor"))
                embedded_kind, embedded_bytes, embedded_names, cmap_count, note = _inspect_embedded_font(descriptor)

                results.append(PDFFontInfo(
                    page_number=page_number,
                    resource_name=str(resource_name),
                    base_font=base_font,
                    subtype=subtype,
                    encoding=encoding,
                    base_encoding=base_encoding,
                    differences_count=differences_count,
                    has_to_unicode_map=to_unicode,
                    embedded_font_kind=embedded_kind,
                    embedded_font_bytes=embedded_bytes,
                    embedded_font_names=embedded_names,
                    embedded_cmap_codepoints=cmap_count,
                    inspection_note=note,
                ))

        if not results:
            notes.append("No page-level font resources were found; the PDF may be image-only or use unusual resource structures.")
        if results and not any(item.has_to_unicode_map for item in results):
            notes.append("No ToUnicode maps were found in inspected fonts; extracted character mapping may be incomplete or incorrect.")
        if any(item.embedded_cmap_codepoints is not None for item in results):
            notes.append("Embedded font cmap counts describe glyph mappings, not proof of correct Bangla Unicode text.")
        return PDFFontDiagnostic(
            page_count=page_count,
            fonts=tuple(results),
            pages_without_font_resources=tuple(pages_without_fonts),
            notes=tuple(notes),
        )
    except TeletalkPDFFontDiagnosticError:
        raise
    except Exception as exc:
        raise TeletalkPDFFontDiagnosticError("Could not inspect fonts in the validated PDF.") from exc
