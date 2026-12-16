"""Unit tests for the read-only Teletalk API adapter."""

import unittest
from unittest.mock import Mock

from teletalk_adapter import _records_and_count, build_candidate, fetch_all_pages


class TeletalkAdapterTests(unittest.TestCase):
    def test_records_and_count_reads_current_teletalk_envelope(self):
        jobs = [{"job_id": "GJOB001"}, {"job_id": "GJOB002"}]
        records, total = _records_and_count({
            "status": "success",
            "statusCode": 200,
            "count": 419,
            "govtJobs": jobs,
        })
        self.assertEqual(records, jobs)
        self.assertEqual(total, 419)

    def test_records_and_count_supports_legacy_data_envelope(self):
        jobs = [{"job_id": "GJOB001"}]
        records, total = _records_and_count({
            "status": "success",
            "data": jobs,
            "count": 1,
        })
        self.assertEqual(records, jobs)
        self.assertEqual(total, 1)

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

    def test_non_url_application_site_is_left_empty(self):
        candidate = build_candidate({
            "job_id": "GJOB15487",
            "job_title": "Post",
            "application_site": "14.31.00000.207.11.0001.26.69",
            "job_utilities_govtorganization": {"name": "Test Organization"},
        })
        self.assertIsNone(candidate.applicationUrl)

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
        first_page = [{"job_id": f"GJOB{i:03d}"} for i in range(1, 21)]
        second_page = [{"job_id": "GJOB020"}, {"job_id": "GJOB021"}]
        responses = []
        for records in (first_page, second_page):
            response = Mock()
            response.raise_for_status = Mock()
            response.json.return_value = {
                "status": "success",
                "count": 21,
                "govtJobs": records,
            }
            responses.append(response)

        session = Mock()
        session.get.side_effect = responses

        records, total = fetch_all_pages(session, "govt-jobs/list", max_pages=5)
        self.assertEqual(total, 21)
        self.assertEqual(len(records), 21)
        self.assertEqual(len({item["job_id"] for item in records}), 21)
        self.assertEqual(session.get.call_count, 2)


if __name__ == "__main__":
    unittest.main()
