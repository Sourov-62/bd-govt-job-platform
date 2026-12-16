"""Tests for Teletalk notice attachment classification."""
import unittest

from teletalk_attachment import classify_teletalk_attachment


class TeletalkAttachmentTests(unittest.TestCase):
    def test_pdf_is_classified_as_pdf(self):
        result = classify_teletalk_attachment("notice_file/notice.pdf")
        self.assertEqual(result.attachment_type, "pdf")
        self.assertEqual(
            result.url,
            "https://alljobs.teletalk.com.bd/media/notice_file/notice.pdf",
        )

    def test_jpeg_is_classified_as_image(self):
        result = classify_teletalk_attachment("notice_file/Screenshot_20230212_182919.jpg")
        self.assertEqual(result.attachment_type, "image")
        self.assertTrue(result.url.endswith(".jpg"))

    def test_png_is_classified_as_image(self):
        result = classify_teletalk_attachment("notice_file/scan.PNG")
        self.assertEqual(result.attachment_type, "image")

    def test_unknown_extension_is_unsupported(self):
        result = classify_teletalk_attachment("notice_file/notice.docx")
        self.assertEqual(result.attachment_type, "unsupported")
        self.assertIsNone(result.url)

    def test_rejects_unsafe_or_external_paths(self):
        for value in (
            "../notice_file/a.pdf",
            "notice_file/../a.pdf",
            "https://example.com/notice_file/a.pdf",
            "notice_file//a.pdf",
            "notice_file/a\\b.pdf",
        ):
            with self.subTest(value=value):
                result = classify_teletalk_attachment(value)
                self.assertEqual(result.attachment_type, "unsupported")
                self.assertIsNone(result.url)

    def test_missing_value_is_reported(self):
        self.assertEqual(classify_teletalk_attachment(None).attachment_type, "missing")


if __name__ == "__main__":
    unittest.main()
