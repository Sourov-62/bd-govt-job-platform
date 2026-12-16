"""Tests for conservative notice metadata extraction."""
import unittest
from datetime import date

from models.notice import NoticeType
from notice_metadata_extractor import extract_notice_metadata


class NoticeMetadataExtractorTests(unittest.TestCase):
    def test_extracts_exam_notice_fields_and_bengali_digits(self):
        text = """[Page 1]
বাংলাদেশ সরকারি কর্ম কমিশন
লিখিত পরীক্ষার সময়সূচি
প্রকাশের তারিখ: ০৫/০৩/২০২৬
পরীক্ষা অনুষ্ঠিত হবে: ১২/০৩/২০২৬
"""
        result = extract_notice_metadata(text)
        self.assertEqual(result.organization, "বাংলাদেশ সরকারি কর্ম কমিশন")
        self.assertEqual(result.title, "লিখিত পরীক্ষার সময়সূচি")
        self.assertEqual(result.notice_type, NoticeType.EXAM_DATE)
        self.assertEqual(result.publication_date, date(2026, 3, 5))
        self.assertEqual(result.exam_date, date(2026, 3, 12))
        self.assertGreater(result.title_confidence, 0.0)
        self.assertGreater(result.organization_confidence, 0.0)

    def test_classifies_admit_card_and_ignores_camscanner(self):
        result = extract_notice_metadata("[Page 1]\nCamScanner\nপ্রবেশপত্র ডাউনলোড সংক্রান্ত বিজ্ঞপ্তি")
        self.assertEqual(result.notice_type, NoticeType.ADMIT_CARD)
        self.assertNotEqual(result.title, "CamScanner")

    def test_ambiguous_notice_type_is_not_guessed(self):
        result = extract_notice_metadata(
            "গণপ্রজাতন্ত্রী বাংলাদেশ সরকার\n"
            "নিয়োগ পরীক্ষার বিজ্ঞপ্তি\n"
            "প্রবেশপত্র ডাউনলোড\n"
            "পরীক্ষার ফলাফল প্রকাশ"
        )
        self.assertEqual(result.notice_type, NoticeType.OTHER)
        self.assertLess(result.classification_confidence, 0.5)

    def test_numeric_or_government_header_is_not_used_as_title(self):
        result = extract_notice_metadata(
            "গণপ্রজাতন্ত্রী বাংলাদেশ সরকার\n"
            "11006\n"
            "00000000001 1000 1"
        )
        self.assertIsNone(result.title)
        self.assertEqual(result.title_confidence, 0.0)

    def test_body_sentence_is_not_used_as_organization(self):
        result = extract_notice_metadata(
            "গণপ্রজাতন্ত্রী বাংলাদেশ সরকার\n"
            "এতদ্বারা সংশ্লিষ্ট সকলের অবগতির জন্য জানানো যাচ্ছে যে অধিদপ্তর..."
        )
        self.assertIsNone(result.organization)
        self.assertEqual(result.organization_confidence, 0.0)

    def test_unknown_or_empty_text_keeps_fields_empty(self):
        result = extract_notice_metadata("")
        self.assertIsNone(result.title)
        self.assertIsNone(result.organization)
        self.assertEqual(result.notice_type, NoticeType.OTHER)
        self.assertIsNone(result.publication_date)
        self.assertIsNone(result.exam_date)
        self.assertEqual(result.classification_confidence, 0.0)

    def test_invalid_date_is_not_returned(self):
        result = extract_notice_metadata("প্রকাশের তারিখ: ৩২/১৩/২০২৬")
        self.assertIsNone(result.publication_date)


if __name__ == "__main__":
    unittest.main()
