import unittest

from teletalk_notice_adapter import build_notice_candidate
from models.notice import NoticeType


class TeletalkNoticeAdapterTests(unittest.TestCase):
    def test_result_flag_classifies_result(self):
        candidate = build_notice_candidate({
            "id": 6485,
            "job_id": "GJOB6485",
            "job_title": "সহকারী পরিচালক",
            "is_result": True,
            "admit_card": False,
            "published_date": "2023-05-09T18:00:00.000Z",
            "notice_upload": "notice_file/result.pdf",
            "job_utilities_govtorganization": {"name": "Test Organization"},
        })
        self.assertEqual(candidate.noticeType, NoticeType.RESULT)
        self.assertEqual(candidate.relatedJobId, "GJOB6485")
        self.assertTrue(str(candidate.pdfUrl).endswith("/media/notice_file/result.pdf"))
        self.assertEqual(candidate.publicationStatus, "pending_review")

    def test_unknown_notice_is_not_guessed(self):
        candidate = build_notice_candidate({
            "id": 4727,
            "job_id": "GJOB4727",
            "job_title": "সাঁট মুদ্রাক্ষরিক",
            "is_result": False,
            "admit_card": False,
            "notice_upload": "notice_file/99.pdf",
        })
        self.assertEqual(candidate.noticeType, NoticeType.OTHER)
        self.assertEqual(candidate.classificationConfidence, 0.50)

    def test_unsafe_or_missing_pdf_path_is_empty(self):
        candidate = build_notice_candidate({
            "id": 12,
            "job_id": "GJOB12",
            "job_title": "Test",
            "notice_upload": "../secret.pdf",
            "notice_download_url": "http://organization.example/",
        })
        self.assertIsNone(candidate.pdfUrl)


if __ (False) else None:
    pass


if __name__ == "__main__":
    unittest.main()
