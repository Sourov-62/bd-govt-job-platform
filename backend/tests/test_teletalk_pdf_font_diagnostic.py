"""Unit tests for read-only PDF font diagnostics."""
import unittest
from io import BytesIO

from pypdf import PdfWriter

from teletalk_pdf import ValidatedTeletalkPDF
from teletalk_pdf_font_diagnostic import (
    TeletalkPDFFontDiagnosticError,
    diagnose_teletalk_pdf_fonts,
)


def make_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class TeletalkPDFFontDiagnosticTests(unittest.TestCase):
    def _pdf(self, content: bytes) -> ValidatedTeletalkPDF:
        return ValidatedTeletalkPDF(
            url="https://alljobs.teletalk.com.bd/media/notice_file/test.pdf",
            content_type="application/pdf",
            size_bytes=len(content),
            sha256="a" * 64,
            content=content,
        )

    def test_blank_pdf_returns_no_fonts_without_failure(self):
        result = diagnose_teletalk_pdf_fonts(self._pdf(make_pdf()))
        self.assertEqual(result.page_count, 1)
        self.assertEqual(result.fonts, ())
        self.assertEqual(result.pages_without_font_resources, (1,))
        self.assertTrue(result.notes)

    def test_invalid_pdf_is_rejected(self):
        with self.assertRaises(TeletalkPDFFontDiagnosticError):
            diagnose_teletalk_pdf_fonts(self._pdf(b"%PDF-not-real"))

    def test_result_can_be_converted_to_json_friendly_dict(self):
        result = diagnose_teletalk_pdf_fonts(self._pdf(make_pdf())).as_dict()
        self.assertEqual(result["font_count"], 0)
        self.assertEqual(result["page_count"], 1)


if __name__ == "__main__":
    unittest.main()
