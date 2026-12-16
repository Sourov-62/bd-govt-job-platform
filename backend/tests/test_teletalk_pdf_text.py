"""Tests for bounded Teletalk PDF text extraction and diagnostics."""
import unittest
from io import BytesIO

from pypdf import PdfWriter

from teletalk_pdf import ValidatedTeletalkPDF
from teletalk_pdf_text import (
    TeletalkPDFExtractionError,
    _diagnose_text,
    extract_teletalk_pdf_text,
)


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
        self.assertEqual(extracted.text_quality, "empty")
        self.assertEqual(extracted.bangla_char_count, 0)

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

    def test_diagnostics_detect_bangla_text(self):
        quality, bangla_count, replacement_count, ratio = _diagnose_text(
            "বাংলাদেশ সরকারি কর্ম কমিশন"
        )
        self.assertEqual(quality, "bangla_detected")
        self.assertGreater(bangla_count, 0)
        self.assertEqual(replacement_count, 0)

    def test_diagnostics_keep_normal_english_as_latin_or_other(self):
        quality, bangla_count, replacement_count, ratio = _diagnose_text(
            "Government of Bangladesh Public Service Commission"
        )
        self.assertEqual(quality, "latin_or_other")
        self.assertEqual(bangla_count, 0)
        self.assertEqual(replacement_count, 0)

    def test_diagnostics_flag_replacement_characters(self):
        quality, bangla_count, replacement_count, ratio = _diagnose_text(
            "Notice title \uFFFD corrupted text"
        )
        self.assertEqual(quality, "suspect_encoding")
        self.assertEqual(replacement_count, 1)


if __name__ == "__main__":
    unittest.main()
