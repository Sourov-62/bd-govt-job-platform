"""Integration tests for attachment metadata on Teletalk notice candidates."""
import unittest

from teletalk_notice_adapter import build_notice_candidate


def make_record(upload):
    return {
        "id": 4689,
        "job_id": "GJOB123",
        "job_title_bn": "টেক্সিডার্মিস্ট",
        "published_date": "2023-02-12T00:00:00Z",
        "notice_upload": upload,
        "job_utilities_govtorganization": {"name_bn": "পরীক্ষামূলক প্রতিষ্ঠান"},
    }


class TeletalkNoticeAttachmentIntegrationTests(unittest.TestCase):
    def test_jpeg_notice_is_not_exposed_as_pdf(self):
        candidate = build_notice_candidate(
            make_record("notice_file/Screenshot_20230212_182919.jpg")
        )
        self.assertEqual(candidate.attachmentType, "image")
        self.assertIsNone(candidate.pdfUrl)
        self.assertTrue(str(candidate.attachmentUrl).endswith(".jpg"))

    def test_pdf_notice_keeps_pdf_url(self):
        candidate = build_notice_candidate(make_record("notice_file/notice.pdf"))
        self.assertEqual(candidate.attachmentType, "pdf")
        self.assertEqual(str(candidate.pdfUrl), str(candidate.attachmentUrl))

    def test_unsupported_attachment_has_no_download_url(self):
        candidate = build_notice_candidate(make_record("notice_file/notice.docx"))
        self.assertEqual(candidate.attachmentType, "unsupported")
        self.assertIsNone(candidate.pdfUrl)
        self.assertIsNone(candidate.attachmentUrl)


if __name__ == "__main__":
    unittest.main()
