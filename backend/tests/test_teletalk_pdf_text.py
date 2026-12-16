"""Tests for bounded Teletalk PDF text extraction."""
import unittest
from io import BytesIO
from unittest.mock import Mock

from pypdf import PdfWriter

from teletalk_pdf import ValidatedTeletalkPDF
from teletalk_pdf_text import extract_teletalk_pdf_text, TeletalkPDFExtractionError


def make_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class TeletalkPDFTextTests(unittest.TestCase):
    def test_blank_pdf_is_reported_as_likely_scanned_or_image_only(self):
        content = make_pdf()
        pdf = ValidatedTeletalkPDF(
            url="https://alljobs.teletalk.com.bd/media/notice_file/test.pdf",
            content_type="application/pdf",
            size_bytes=len(content),
            sha256="a" * 64,
            content=content,
        )
        extracted = extract_teletalk_pdf_text(pdf)
        self.assertEqual(extracted.page_count, 1)
        self.assertEqual(extracted.pages_with_text, 0)
        self.assertTrue(extracted.is_likely_scanned)
        self.assertEqual(extracted.text, "")

    def test_invalid_pdf_bytes_are_rejected(self):
        pdf = ValidatedTeletalkPDF(
            url="https://alljobs.teletalk.com.bd/media/notice_file/test.pdf",
            content_type="application/pdf",
            size_bytes=12,
            sha256="b" * 64,
            content=b"%PDF-not-real",
        )
        with self.assertRaises(TeletalkPDFExtractionError):
            extract_teletalk_pdf_text(pdf)


if __name__ == "__main__":
    unittest.main()
