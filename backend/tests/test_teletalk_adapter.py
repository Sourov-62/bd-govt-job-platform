"""Unit tests for the read-only Teletalk API adapter."""

import unittest
from unittest.mock import Mock

from teletalk_adapter import build_candidate, fetch_all_pages


class TeletalkAdapterTests(unittest.TestCase):
    def test_build_candidate_keeps_unknown_fields_empty(self):
        candidate = build_candidate({
            "id": 7,
            "job_id": "GJOB100",
            "job_title": "Office Assistant",
            "job_title_bn": "অফিস সহকারী",
            "vacancy": 12,
            "vacancy_not_specific": False,
            "published_date": "2026-12-13T04:00:00Z",
            "deadline_date": "2027-01-02T10:00:00Z",
            "organization_id": 5,
            "application_site": "https://example.teletalk.com.bd/",
            "job_utilities_govtorganization": {"name_bn": "পরীক্ষামূলক দপ্তর", "short_name": "TEST"},
        })
        self.assertEqual(candidate.postTitle, "অফিস সহকারী")
        self.assertEqual(candidate.vacancies, 12)
        self.assertIsNone(candidate.grade)
        self.assertIsNone(candidate.examDate)
        self.assertIsNone(candidate.syllabus)
        self.assertEqual(candidate.publicationStatus.value, "pending_review")
        self.assertEqual(candidate.verificationStatus.value, "unverified")
        self.assertEqual(candidate.extractionMethod, "teletalk_api")

    def test_non_specific_vacancy_is_none(self):
        candidate = build_candidate({
            "job_id": "GJOB101",
            "job_title": "Post",
            "vacancy": 999,
            "vacancy_not_specific": True,
            "job_utilities_govtorganization": {"name": "Test Organization"},
        })
        self.assertIsNone(candidate.vacancies)

    def test_fetch_all_pages_deduplicates_job_ids(self):
        session = Mock()
        session.get.side_effect = [
            Mock(
                status_code=200,
                json=lambda: {"status": "success", "data": [
                    {"job_id": "A"}, {"job_id": "B"}
                ], "count": 3},
            ),
            Mock(
                status_code=200,
                json=lambda: {"status": "success", "data": [
                    {"job_id": "B"}, {"job_id": "C"}
                ], "count": 3},
            ),
            Mock(
                status_code=200,
                json=lambda: {"status": "success", "data": [], "count": 3},
            ),
        ]
        # fetch_all_pages calls raise_for_status() and json() on each response.
        for response in session.get.side_effect:
            response.raise_for_status = Mock()
        records, total = fetch_all_pages(session, "govt-jobs/list", max_pages=5)
        self.assertEqual(total, 3)
        self.assertEqual([item["job_id"] for item in records], ["A", "B", "C"])


if __name__ == "__main__":
    unittest.main()
