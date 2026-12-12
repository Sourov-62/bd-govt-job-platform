"""Unit tests for the circular candidate validation model.

Run from the backend directory with: python -m unittest discover -s tests -v
"""

import unittest

from pydantic import ValidationError

from models.circular import (
    CircularCandidate,
    PublicationStatus,
    VerificationStatus,
)


def valid_candidate_data():
    return {
        "organization": "Bangladesh Public Service Commission",
        "organizationKey": "bpsc",
        "postTitle": "Example Officer",
        "sourceId": "bpsc_main",
        "sourceUrl": "https://bpsc.gov.bd/",
        "sourceDocumentHash": "a" * 64,
    }


class CircularCandidateTests(unittest.TestCase):
    def test_candidate_defaults_to_unpublished_review_state(self):
        candidate = CircularCandidate(**valid_candidate_data())

        self.assertEqual(candidate.publicationStatus, PublicationStatus.PENDING_REVIEW)
        self.assertEqual(candidate.verificationStatus, VerificationStatus.UNVERIFIED)
        self.assertIsNone(candidate.releaseDate)
        self.assertIsNone(candidate.applyDeadline)
        self.assertIsNone(candidate.examDate)
        self.assertIsNone(candidate.syllabus)

    def test_valid_official_fields_are_accepted(self):
        data = valid_candidate_data()
        data.update({"grade": "9th", "vacancies": 12, "extractionConfidence": 0.85})
        candidate = CircularCandidate(**data)

        self.assertEqual(candidate.vacancies, 12)
        self.assertEqual(candidate.extractionConfidence, 0.85)

    def test_invalid_document_hash_is_rejected(self):
        data = valid_candidate_data()
        data["sourceDocumentHash"] = "not-a-sha256-hash"

        with self.assertRaises(ValidationError):
            CircularCandidate(**data)

    def test_negative_vacancy_count_is_rejected(self):
        data = valid_candidate_data()
        data["vacancies"] = -1

        with self.assertRaises(ValidationError):
            CircularCandidate(**data)

    def test_confidence_outside_zero_to_one_is_rejected(self):
        data = valid_candidate_data()
        data["extractionConfidence"] = 1.1

        with self.assertRaises(ValidationError):
            CircularCandidate(**data)

    def test_unknown_fields_are_rejected(self):
        data = valid_candidate_data()
        data["inventedExamDate"] = "2027-01-01"

        with self.assertRaises(ValidationError):
            CircularCandidate(**data)

    def test_required_source_provenance_cannot_be_omitted(self):
        data = valid_candidate_data()
        del data["sourceDocumentHash"]

        with self.assertRaises(ValidationError):
            CircularCandidate(**data)


if __name__ == "__main__":
    unittest.main()
