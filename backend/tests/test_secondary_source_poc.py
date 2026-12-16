"""Offline tests for the secondary-source read-only POC."""
import unittest
from unittest.mock import Mock

from secondary_source_poc import (
    SOURCES,
    ListingItem,
    _extract_fields,
    _host_allowed,
    _is_article_url,
    _listing_items,
    _normalise_date,
    _parse_detail,
    _duplicate_groups,
)


class SecondarySourcePOCTests(unittest.TestCase):
    def test_host_allowlist_rejects_lookalikes_and_http(self):
        allowed = ["bdgovtnotice.com"]
        self.assertTrue(_host_allowed("https://www.bdgovtnotice.com/post/", allowed))
        self.assertFalse(_host_allowed("http://bdgovtnotice.com/post/", allowed))
        self.assertFalse(_host_allowed("https://bdgovtnotice.com.evil.test/post/", allowed))

    def test_article_url_rules_for_biddabari(self):
        source = next(item for item in SOURCES if item["id"] == "biddabari")
        self.assertTrue(_is_article_url("https://biddabari.com/job-circular-details/example", source))
        self.assertFalse(_is_article_url("https://biddabari.com/public/job-circular", source))
        self.assertFalse(_is_article_url("https://storage.biddabari.online/file.pdf", source))

    def test_listing_parser_extracts_live_mcq_detail_links(self):
        source = next(item for item in SOURCES if item["id"] == "live_mcq")
        html = """
        <article><h2><a href="/blog/sample-job-circular-2026">একটি সরকারি চাকরির নিয়োগ বিজ্ঞপ্তি ২০২৬</a></h2>
        <p>প্রকাশ ১৫/১২/২০২৬</p></article>
        <a href="/blog/category/job-circular">Category</a>
        """
        items = _listing_items(source, source["listing_urls"][0], html, 10)
        self.assertEqual(len(items), 1)
        self.assertIn("/blog/sample-job-circular-2026", items[0].detail_url)
        self.assertIn("একটি সরকারি চাকরি", items[0].title)

    def test_listing_parser_keeps_listing_only_card_without_inventing_detail_url(self):
        source = next(item for item in SOURCES if item["id"] == "biddabari")
        html = "<div><h4>বাংলাদেশের একটি সরকারি চাকরির নিয়োগ বিজ্ঞপ্তি</h4><p>Deadline 12 Jan 2027</p></div>"
        items = _listing_items(source, source["listing_urls"][0], html, 10)
        self.assertEqual(len(items), 1)
        self.assertIsNone(items[0].detail_url)

    def test_bengali_date_normalisation(self):
        self.assertEqual(_normalise_date("১৫/১২/২০২৬"), "2026-12-15")
        self.assertEqual(_normalise_date("2026-12-15"), "2026-12-15")
        self.assertIsNone(_normalise_date("32/13/2026"))

    def test_extract_fields_only_returns_labelled_dates(self):
        soup = Mock()
        soup.find_all.return_value = []
        fields = _extract_fields(
            "আবেদন শুরু: ২২/১২/২০২৬। আবেদনের শেষ তারিখ: ২০/০১/২০২৭। গ্রেড-৯। মোট পদসংখ্যা: ১৩৮",
            "Sample circular",
            "https://example.com/post/",
            soup,
        )
        self.assertEqual(fields["application_start"], "2026-12-22")
        self.assertEqual(fields["application_deadline"], "2027-01-20")
        self.assertEqual(fields["grade"], "9")
        self.assertEqual(fields["vacancies"], 138)

    def test_detail_parser_uses_heading_and_keeps_missing_fields_null(self):
        item = ListingItem("live_mcq", "Live MCQ", "Listing title", "https://web.livemcq.com/blog/category/job-circular",
                           "https://web.livemcq.com/blog/post", "Listing context")
        html = "<html><h1>বিআইডব্লিউটিএ নিয়োগ বিজ্ঞপ্তি</h1><article><p>আবেদন শেষ তারিখ: ২০/০১/২০২৭</p></article></html>"
        result = _parse_detail(item, html, item.detail_url)
        self.assertEqual(result["title"], "বিআইডব্লিউটিএ নিয়োগ বিজ্ঞপ্তি")
        self.assertEqual(result["application_deadline"], "2027-01-20")
        self.assertIsNone(result["application_start"])
        self.assertEqual(result["organization"], "বিআইডব্লিউটিএ")


    def test_bengali_and_english_month_name_dates(self):
        from secondary_source_poc import _normalise_date, _date_tokens
        self.assertEqual(_normalise_date("৩০ নভেম্বর ২০২৬"), "2026-11-30")
        self.assertEqual(_normalise_date("21 December 2026"), "2026-12-21")
        self.assertEqual(_normalise_date("২২ ডিসেম্বর", 2026), "2026-12-22")
        dates = _date_tokens("আবেদন ৩০ নভেম্বর থেকে ২৭ ডিসেম্বর ২০২৬", 2026)
        self.assertEqual([x["value"] for x in dates], ["2026-11-30", "2026-12-27"])

    def test_multiple_application_period_dates_are_not_collapsed(self):
        from bs4 import BeautifulSoup
        text = """অনলাইন আবেদন শুরু:
৩০ নভেম্বর ২১ ডিসেম্বর ২০২৬ ইং সকাল ১০:০০ টা।
অনলাইন আবেদন শেষ:
২৭ ডিসেম্বর ২০২৬ ও ১৭ জানুয়ারি ২০২৭ রাত ১১:৫৯ মিনিট।"""
        fields = _extract_fields(text, "বাংলাদেশ ব্যাংক নিয়োগ বিজ্ঞপ্তি ২০২৬", "https://example.com/", BeautifulSoup("", "html.parser"))
        self.assertEqual([x["value"] for x in fields["evidence"]["application_start"]], ["2026-11-30", "2026-12-21"])
        self.assertEqual([x["value"] for x in fields["evidence"]["application_deadline"]], ["2026-12-27", "2027-01-17"])
        self.assertEqual(len(fields["application_periods"]), 2)
        self.assertNotIn("application_period_count_mismatch", fields["validation_flags"])

    def test_composite_vacancies_are_summed_and_title_checked(self):
        from bs4 import BeautifulSoup
        fields = _extract_fields(
            "মোট ০১+০১টি ক্যাটাগরি পদে ১৮+১৫০ জন যোগ্য প্রার্থী নিয়োগ দেওয়া হবে।",
            "১৬৮ পদে বাংলাদেশ ব্যাংক নিয়োগ বিজ্ঞপ্তি ২০২৬",
            "https://example.com/", BeautifulSoup("", "html.parser"),
        )
        self.assertEqual(fields["vacancies"], 168)
        self.assertEqual(fields["vacancy_breakdown"], [18, 150])
        self.assertEqual(fields["evidence"]["title_vacancy"], 168)
        self.assertEqual(fields["validation_flags"], [])

    def test_multiple_grades_are_exposed_but_not_silently_reduced(self):
        from bs4 import BeautifulSoup
        fields = _extract_fields(
            "পদসমূহ গ্রেড-৪ এবং গ্রেড-১০ ও গ্রেড-১২।",
            "একটি নিয়োগ বিজ্ঞপ্তি ২০২৬",
            "https://example.com/", BeautifulSoup("", "html.parser"),
        )
        self.assertIsNone(fields["grade"])
        self.assertEqual(fields["grades"], [4, 10, 12])
        self.assertIn("multiple_grade_values_review_required", fields["validation_flags"])

    def test_biam_title_organization_fallback_is_clean(self):
        from bs4 import BeautifulSoup
        fields = _extract_fields(
            "বিয়াম ফাউন্ডেশন কর্তৃপক্ষ হতে বিয়াম ফাউন্ডেশন নিয়োগ বিজ্ঞপ্তি প্রকাশ হয়েছে।",
            "৬৫ পদে বিয়াম ফাউন্ডেশন নিয়োগ ২০২৬ সার্কুলার | BIAM Foundation Job Circular 2026",
            "https://example.com/", BeautifulSoup("", "html.parser"),
        )
        self.assertEqual(fields["organization"], "বিয়াম ফাউন্ডেশন")

    def test_publication_date_excludes_age_cutoff_and_application_dates(self):
        from bs4 import BeautifulSoup
        text = """বিজ্ঞপ্তি প্রকাশ:
        ১৪ ডিসেম্বর ২০২৬
        মোট পদসংখ্যা ১৩৮টি
        গ্রেড-৯ থেকে গ্রেড-২০
        বয়সসীমা গণনার তারিখ
        ০১-১২-২০২৬
        আবেদন শুরু: ২২ ডিসেম্বর ২০২৬
        আবেদনের শেষ তারিখ: ২০ জানুয়ারি ২০২৭"""
        fields = _extract_fields(
            text, "BIWTA নিয়োগ বিজ্ঞপ্তি ২০২৬", "https://example.com/",
            BeautifulSoup("", "html.parser"),
        )
        self.assertEqual(fields["publication_date"], "2026-12-14")
        self.assertEqual(fields["application_start"], "2026-12-22")
        self.assertEqual(fields["application_deadline"], "2027-01-20")
        publication_evidence = fields["evidence"]["publication_date"]
        self.assertEqual([item["value"] for item in publication_evidence], ["2026-12-14"])

    def test_narrative_publication_date_does_not_capture_later_application_dates(self):
        from bs4 import BeautifulSoup
        text = """০৮ ডিসেম্বর ২০২৬ তারিখে প্রকাশিত এই বিজ্ঞপ্তি অনুযায়ী
        অনলাইনে আবেদন চলবে ১৩ ডিসেম্বর ২০২৬ থেকে ১২ জানুয়ারি ২০২৭ পর্যন্ত।"""
        fields = _extract_fields(
            text, "ভূমি মন্ত্রণালয় নিয়োগ বিজ্ঞপ্তি ২০২৬", "https://example.com/",
            BeautifulSoup("", "html.parser"),
        )
        self.assertEqual(fields["publication_date"], "2026-12-08")
        self.assertEqual(fields["application_start"], "2026-12-13")
        self.assertEqual(fields["application_deadline"], "2027-01-12")

    def test_source_post_date_is_not_used_as_circular_publication_date(self):
        item = ListingItem("bd_govt_notice", "BD Govt Notice", "Circular title", "https://bdgovtnotice.com/",
                           "https://bdgovtnotice.com/post/", "Listing context")
        html = """<html><time datetime="2026-12-16T10:00:00+06:00">December 16, 2026</time>
        <article><p>এই বিজ্ঞপ্তি ২০ নভেম্বর ২০২৬ তারিখে প্রকাশিত হয়েছে।</p></article></html>"""
        result = _parse_detail(item, html, item.detail_url)
        self.assertEqual(result["source_post_date"], "2026-12-16")
        self.assertEqual(result["publication_date"], "2026-11-20")


    def test_generic_organization_homepage_is_not_application_url(self):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup("""
        <div>
          <a href="https://www.banbeis.gov.bd/">আবেদন সংক্রান্ত তথ্য</a>
          <a href="https://banbeis.teletalk.com.bd/">Online Application</a>
        </div>
        """, "html.parser")
        fields = _extract_fields(
            "ব্যানবেইস নিয়োগ বিজ্ঞপ্তি", "ব্যানবেইস নিয়োগ বিজ্ঞপ্তি ২০২৬",
            "https://web.livemcq.com/blog/post/", soup,
        )
        self.assertEqual(fields["application_url"], "https://banbeis.teletalk.com.bd/")

    def test_duplicate_groups_match_same_normalised_title(self):
        records = [
            {"title": "বাংলাদেশ ব্যাংক নিয়োগ বিজ্ঞপ্তি ২০২৬", "source_id": "live_mcq", "detail_url": "a"},
            {"title": "বাংলাদেশ ব্যাংক নিয়োগ বিজ্ঞপ্তি ২০২৬", "source_id": "biddabari", "detail_url": "b"},
            {"title": "অন্য বিজ্ঞপ্তি", "source_id": "bd_govt_notice", "detail_url": "c"},
        ]
        groups = _duplicate_groups(records)
        self.assertEqual(len(groups), 1)
        self.assertEqual(set(groups[0]["sources"]), {"live_mcq", "biddabari"})


    def test_bd_govt_notice_listing_excludes_tools_and_exam_results(self):
        source = next(item for item in SOURCES if item["id"] == "bd_govt_notice")
        html = """
        <article><a href="/djmu-job-circular/">১৪ পদে জুলাই গণঅভ্যুত্থান অধিদপ্তর নিয়োগ বিজ্ঞপ্তি ২০২৬</a></article>
        <article><a href="/ssc-result/">SSC Result</a></article>
        <article><a href="/cv-maker/">CV Maker</a></article>
        <article><a href="/age-calculator/">Age Calculator</a></article>
        """
        items = _listing_items(source, source["listing_urls"][0], html, 10)
        self.assertEqual(len(items), 1)
        self.assertIn("নিয়োগ বিজ্ঞপ্তি", items[0].title)

    def test_invalid_grade_numbers_are_rejected_and_title_org_is_used(self):
        soup = Mock()
        soup.find_all.return_value = []
        fields = _extract_fields(
            "পুলিশ এসআই পদে নিয়োগ। গ্রেড-৩২।",
            "পুলিশ এসআই নিয়োগ বিজ্ঞপ্তি ২০২৬",
            "https://example.com/post/",
            soup,
        )
        self.assertIsNone(fields["grade"])
        self.assertEqual(fields["organization"], "পুলিশ এসআই")

    def test_application_link_does_not_select_related_discovery_article(self):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup("""
        <div>
          <a href="https://web.livemcq.com/blog/another-job-circular">Related circular</a>
          <a href="https://dgbpo.teletalk.com.bd/">Online Application</a>
        </div>
        """, "html.parser")
        fields = _extract_fields(
            "ডাক অধিদপ্তর নিয়োগ বিজ্ঞপ্তি", "ডাক অধিদপ্তর নিয়োগ বিজ্ঞপ্তি",
            "https://web.livemcq.com/blog/post/", soup,
        )
        self.assertEqual(fields["application_url"], "https://dgbpo.teletalk.com.bd/")


if __name__ == "__main__":
    unittest.main()


def _fields(text, title="নিয়োগ বিজ্ঞপ্তি ২০২৬"):
    from bs4 import BeautifulSoup
    return _extract_fields(text, title, "https://example.com/", BeautifulSoup("", "html.parser"))


class SecondaryParserDateAccuracyTests(unittest.TestCase):
    def test_labelled_fee_deadline_is_separate_from_application_deadline(self):
        f = _fields("আবেদন শুরু: ০৩ ডিসেম্বর ২০২৬\nআবেদনের শেষ তারিখ: ২৩ ডিসেম্বর ২০২৬\n"
                    "ফি জমা দেওয়ার শেষ তারিখ: ২৬ ডিসেম্বর ২০২৬")
        self.assertEqual(f["application_deadline"], "2026-12-23")
        self.assertEqual(f["fee_payment_deadline"], "2026-12-26")
        self.assertEqual(f["application_periods"], [{"start": "2026-12-03", "deadline": "2026-12-23"}])
        self.assertNotIn("application_period_count_mismatch", f["validation_flags"])

    def test_inline_exam_fee_deadline_does_not_become_second_period(self):
        f = _fields("প্রকাশিত: ২৬ নভেম্বর ২০২৬\nআবেদন শুরু: ৩০ নভেম্বর ২০২৬\n"
                    "আবেদন শেষ: ২৭ ডিসেম্বর ২০২৬\nপরীক্ষার ফি জমার শেষ তারিখ ৩০ ডিসেম্বর ২০২৬")
        self.assertEqual(f["publication_date"], "2026-11-26")
        self.assertEqual(f["application_start"], "2026-11-30")
        self.assertEqual(f["application_deadline"], "2026-12-27")
        self.assertEqual(f["fee_payment_deadline"], "2026-12-30")
        self.assertEqual(len(f["application_periods"]), 1)

    def test_word_containing_fee_letters_is_not_a_fee_label(self):
        f = _fields("অফিস সহকারী পদে আবেদনের শেষ তারিখ ২৬ ডিসেম্বর ২০২৬")
        self.assertEqual(f["application_deadline"], "2026-12-26")
        self.assertIsNone(f["fee_payment_deadline"])

    def test_age_cutoff_after_date_is_not_application_start(self):
        f = _fields("০১ সেপ্টেম্বর ২০২৬ তারিখে প্রার্থীর বয়স ২১ থেকে ৩০ বছর হতে হবে। "
                    "আবেদন চলবে ০৬ ডিসেম্বর ২০২৬ থেকে ২৬ ডিসেম্বর ২০২৬।")
        self.assertEqual(f["application_start"], "2026-12-06")
        self.assertEqual(f["application_deadline"], "2026-12-26")

    def test_age_cutoff_before_date_is_not_application_start(self):
        f = _fields("বয়স গণনার তারিখ ০১ সেপ্টেম্বর ২০২৬; আবেদন চলবে ০৬ ডিসেম্বর ২০২৬ থেকে ২৬ ডিসেম্বর ২০২৬")
        self.assertEqual(f["application_periods"], [{"start": "2026-12-06", "deadline": "2026-12-26"}])

    def test_fee_date_in_narrative_sentence_is_not_the_deadline(self):
        f = _fields("আবেদন চলবে ৩০ নভেম্বর থেকে ২৭ ডিসেম্বর ২০২৬, ফি জমা ৩০ ডিসেম্বর ২০২৬ পর্যন্ত")
        self.assertEqual(f["application_start"], "2026-11-30")
        self.assertEqual(f["application_deadline"], "2026-12-27")

    def test_exam_date_after_deadline_label_is_not_a_deadline(self):
        f = _fields("আবেদনের শেষ তারিখ: ২৬ ডিসেম্বর ২০২৬\nপরীক্ষার তারিখ: ১০ জানুয়ারি ২০২৭")
        self.assertEqual(f["application_deadline"], "2026-12-26")


class SecondaryParserMemorandumDateTests(unittest.TestCase):
    def test_memorandum_date_is_extracted_but_not_promoted_to_publication_date(self):
        f = _fields("স্মারক নং ১২.০১.০০০০.০২৩ তারিখ: ০৯ নভেম্বর ২০২৬\n"
                    "আবেদন শুরু: ১৬ নভেম্বর ২০২৬\nআবেদন শেষ: ১০ ডিসেম্বর ২০২৬")
        self.assertEqual(f["memorandum_date"], "2026-11-09")
        self.assertIsNone(f["publication_date"])
        self.assertIn("publication_date_unconfirmed_memorandum_only", f["validation_flags"])
        self.assertEqual(f["application_start"], "2026-11-16")
        self.assertEqual(f["application_deadline"], "2026-12-10")

    def test_memorandum_search_does_not_cross_into_application_section(self):
        f = _fields("স্মারক নং ১২.০১\nআবেদন শুরুর তারিখ: ১৬ নভেম্বর ২০২৬")
        self.assertIsNone(f["memorandum_date"])
        self.assertEqual(f["application_start"], "2026-11-16")

    def test_explicit_publication_date_wins_and_no_memo_only_flag(self):
        f = _fields("প্রকাশিত: ২৬ নভেম্বর ২০২৬\nস্মারক নং ১২ তারিখ: ২০ নভেম্বর ২০২৬")
        self.assertEqual(f["publication_date"], "2026-11-26")
        self.assertEqual(f["memorandum_date"], "2026-11-20")
        self.assertNotIn("publication_date_unconfirmed_memorandum_only", f["validation_flags"])

    def test_circular_date_label_is_publication_date(self):
        f = _fields("বিজ্ঞপ্তির তারিখ: ০৫ নভেম্বর ২০২৬\nআবেদন শুরু: ১০ নভেম্বর ২০২৬")
        self.assertEqual(f["publication_date"], "2026-11-05")
        self.assertEqual(f["application_start"], "2026-11-10")

    def test_memorandum_date_with_bengali_calendar_prefix(self):
        f = _fields("স্মারক নং ১২ তারিখ: ২৫ কার্তিক ১৪৩৩ বঙ্গাব্দ / ০৯ নভেম্বর ২০২৬ খ্রিষ্টাব্দ")
        self.assertEqual(f["memorandum_date"], "2026-11-09")


class SecondaryParserVacancyCountTests(unittest.TestCase):
    def test_title_category_count_is_not_vacancy_count(self):
        f = _fields("২৮টি পদে মোট ১৫৫ জনকে নিয়োগ দেওয়া হবে।",
                    "সংসদ সচিবালয়ে ২৮ পদে ১৫৫ জনের নিয়োগ বিজ্ঞপ্তি ২০২৬")
        self.assertEqual(f["vacancies"], 155)
        self.assertEqual(f["position_count"], 28)
        self.assertEqual(f["evidence"]["title_vacancy"], 155)
        self.assertNotIn("vacancy_title_detail_mismatch", f["validation_flags"])

    def test_vacancy_comes_from_title_when_body_has_none_and_is_flagged(self):
        f = _fields("আবেদন শুরু: ১০ নভেম্বর ২০২৬", "মৎস্য গবেষণা ইনস্টিটিউটে ১১ পদে ৮১ জন নিয়োগ ২০২৬")
        self.assertEqual(f["vacancies"], 81)
        self.assertEqual(f["position_count"], 11)
        self.assertIn("vacancy_from_title_only", f["validation_flags"])

    def test_category_and_vacancy_from_body_text_only(self):
        f = _fields("সর্বমোট ১১ পদে ৮১ জন নিয়োগ", "একটি নিয়োগ বিজ্ঞপ্তি ২০২৬")
        self.assertEqual((f["vacancies"], f["position_count"]), (81, 11))
        self.assertNotIn("vacancy_from_title_only", f["validation_flags"])

    def test_real_mismatch_between_title_and_body_is_still_flagged(self):
        f = _fields("মোট পদসংখ্যা: ১৫০ জন", "সংসদ সচিবালয়ে ২৮ পদে ১৫৫ জনের নিয়োগ ২০২৬")
        self.assertEqual(f["vacancies"], 150)
        self.assertIn("vacancy_title_detail_mismatch", f["validation_flags"])

    def test_category_count_larger_than_vacancies_is_ignored(self):
        f = _fields("আবেদন শুরু: ১০ নভেম্বর ২০২৬", "১০ পদে ৫ জন নিয়োগ ২০২৬")
        self.assertIsNone(f["position_count"])


class SecondaryParserOrganizationTests(unittest.TestCase):
    def test_list_of_job_titles_is_not_an_organization(self):
        f = _fields("প্রতিষ্ঠান: সহকারী পরিচালক, গোয়েন্দা সহকারী, ট্রেড ইন্সট্রাক্টর",
                    "জাতীয় নিরাপত্তা গোয়েন্দা অধিদপ্তর (NSI) নিয়োগ বিজ্ঞপ্তি ২০২৬")
        self.assertEqual(f["organization"], "জাতীয় নিরাপত্তা গোয়েন্দা অধিদপ্তর (NSI)")
        self.assertIn("organization_candidate_rejected", f["validation_flags"])

    def test_two_position_words_without_commas_are_rejected(self):
        f = _fields("প্রতিষ্ঠান: সহকারী পরিচালক ও উপসহকারী প্রকৌশলী", "নিয়োগ বিজ্ঞপ্তি ২০২৬")
        self.assertIsNone(f["organization"])

    def test_eligibility_sentence_is_not_an_organization(self):
        f = _fields("প্রতিষ্ঠান: প্রার্থীর বয়স ২১ বছর হতে হবে", "নিয়োগ বিজ্ঞপ্তি ২০২৬")
        self.assertIsNone(f["organization"])
        self.assertIn("organization_candidate_rejected", f["validation_flags"])

    def test_valid_labelled_organization_is_kept(self):
        f = _fields("প্রতিষ্ঠান: বাংলাদেশ ব্যাংক", "নিয়োগ বিজ্ঞপ্তি ২০২৬")
        self.assertEqual(f["organization"], "বাংলাদেশ ব্যাংক")
        self.assertNotIn("organization_candidate_rejected", f["validation_flags"])

    def test_title_fallback_drops_vacancy_phrase(self):
        f = _fields("আবেদন শুরু: ১২ নভেম্বর ২০২৬", "সংসদ সচিবালয়ে ২৮ পদে ১৫৫ জনের নিয়োগ বিজ্ঞপ্তি ২০২৬")
        self.assertIn("সংসদ সচিবালয়", f["organization"])
        self.assertNotIn("১৫৫", f["organization"])
        self.assertNotIn("পদে", f["organization"])


class SecondaryParserCompositeAndNoiseTests(unittest.TestCase):
    def test_article_with_two_circulars_keeps_both_windows_and_is_flagged(self):
        f = _fields(
            "প্রকাশিত: ২৬ নভেম্বর ২০২৬\nআবেদন শুরু: ৩০ নভেম্বর ২০২৬\nআবেদন শেষ: ২৭ ডিসেম্বর ২০২৬\n"
            "প্রকাশিত: ১৫ ডিসেম্বর ২০২৬\nআবেদন শুরু: ২১ ডিসেম্বর ২০২৬\nআবেদন শেষ: ১৭ জানুয়ারি ২০২৭")
        self.assertEqual(f["application_periods"], [
            {"start": "2026-11-30", "deadline": "2026-12-27"},
            {"start": "2026-12-21", "deadline": "2027-01-17"},
        ])
        self.assertEqual(f["publication_dates"], ["2026-11-26", "2026-12-15"])
        self.assertIsNone(f["publication_date"])
        self.assertIn("composite_article_review_required", f["validation_flags"])
        self.assertTrue(f["review_required"])

    def test_single_clean_circular_does_not_require_review(self):
        f = _fields("প্রতিষ্ঠান: বাংলাদেশ ব্যাংক\nআবেদন শুরু: ৩০ নভেম্বর ২০২৬\nআবেদন শেষ: ২৭ ডিসেম্বর ২০২৬")
        self.assertEqual(f["validation_flags"], [])
        self.assertFalse(f["review_required"])

    def test_any_validation_flag_requires_review(self):
        f = _fields("পদসমূহ গ্রেড-৪ এবং গ্রেড-১০।")
        self.assertTrue(f["review_required"])

    def test_comment_and_related_sections_are_not_parsed(self):
        html = """<html><body><article><h1>একটি নিয়োগ বিজ্ঞপ্তি ২০২৬</h1>
        <p>আবেদন শুরু: ১৬ নভেম্বর ২০২৬</p><p>আবেদন শেষ: ১০ ডিসেম্বর ২০২৬</p>
        <section id="comments"><p>আবেদনের শেষ তারিখ: ০১ জানুয়ারি ২০২৭</p></section>
        <div class="related-posts"><a href="https://web.livemcq.com/blog/other">আবেদন করুন অন্য</a>
        <p>আবেদন শেষ: ০২ জানুয়ারি ২০২৭</p></div></article></body></html>"""
        item = ListingItem("live_mcq", "Live MCQ", "t", "https://web.livemcq.com/blog/category/job-circular",
                           "https://web.livemcq.com/blog/x", "")
        record = _parse_detail(item, html, "https://web.livemcq.com/blog/x")
        self.assertEqual(record["application_periods"], [{"start": "2026-11-16", "deadline": "2026-12-10"}])
        self.assertIsNone(record["application_url"])


class SecondaryParserIncompleteApplicationWindowTests(unittest.TestCase):
    def test_start_without_deadline_requires_review(self):
        f = _fields("আবেদন শুরু: ০৩ ডিসেম্বর ২০২৬")
        self.assertEqual(f["application_periods"], [
            {"start": "2026-12-03", "deadline": None}
        ])
        self.assertIn("application_period_count_mismatch", f["validation_flags"])
        self.assertTrue(f["review_required"])

    def test_deadline_without_start_requires_review(self):
        f = _fields("আবেদনের শেষ তারিখ: ২৩ ডিসেম্বর ২০২৬")
        self.assertEqual(f["application_periods"], [
            {"start": None, "deadline": "2026-12-23"}
        ])
        self.assertIn("application_period_count_mismatch", f["validation_flags"])
        self.assertTrue(f["review_required"])


def _fields_url(text, title="নিয়োগ বিজ্ঞপ্তি ২০২৬", url="https://example.com/"):
    from bs4 import BeautifulSoup
    return _extract_fields(text, title, url, BeautifulSoup("", "html.parser"))


class SecondaryParserRealOutputAuditTests(unittest.TestCase):
    """Regression cases found during the first real 30-record audit."""

    def test_category_word_title_gives_position_count(self):
        f = _fields_url("মোট পদসংখ্যা: ১৩৮", "বিআইডব্লিউটিএ নিয়োগ ২০২৬ | ১৭ ক্যাটাগরিতে ১৩৮ পদে আবেদন")
        self.assertEqual((f["position_count"], f["vacancies"]), (17, 138))
        self.assertNotIn("vacancy_title_detail_mismatch", f["validation_flags"])

    def test_commas_in_a_real_office_name_do_not_reject_it(self):
        f = _fields_url("আবেদন শুরু: ১০ ডিসেম্বর ২০২৬",
                        "কর কমিশনারের কার্যালয়, কর অঞ্চল-১৮, ঢাকা জেলা নিয়োগ বিজ্ঞপ্তি")
        self.assertEqual(f["organization"], "কর কমিশনারের কার্যালয়, কর অঞ্চল-১৮, ঢাকা জেলা")

    def test_rejection_reason_is_reported(self):
        f = _fields_url("প্রতিষ্ঠান: সহকারী পরিচালক, গোয়েন্দা সহকারী")
        self.assertEqual(f["organization_rejections"][0]["reason"], "list_of_positions")

    def test_deadline_before_start_is_flagged(self):
        f = _fields_url("আবেদন শুরু: ১০ ডিসেম্বর ২০২৬\\nআবেদন শেষ: ০১ নভেম্বর ২০২৬")
        self.assertIn("application_period_inverted", f["validation_flags"])

    def test_several_deadlines_without_starts_need_review(self):
        f = _fields_url("আবেদন শেষ: ২৬ নভেম্বর ২০২৬\\nআবেদনের শেষ তারিখ: ১৬ নভেম্বর ২০২৬")
        self.assertIn("multiple_date_candidates_review_required", f["validation_flags"])
        self.assertTrue(f["review_required"])

    def test_no_application_dates_requires_review(self):
        f = _fields_url("মোট পদসংখ্যা: ১০")
        self.assertIn("no_application_dates_found", f["review_reasons"])
        self.assertTrue(f["review_required"])

    def test_application_start_before_publication_is_flagged(self):
        f = _fields_url("প্রকাশিত: ২৭ নভেম্বর ২০২৬\\nআবেদন শুরু: ২০ নভেম্বর ২০২৬\\nআবেদন শেষ: ০৭ জানুয়ারি ২০২৭")
        self.assertIn("application_start_before_publication", f["validation_flags"])

    def test_url_slug_vacancy_mismatch_is_flagged(self):
        f = _fields_url("মোট পদসংখ্যা: ৫৪", url="https://biddabari.com/job-circular-details/tax-zone-dinajpur-job-circular-2026-6-categories-27-posts")
        self.assertIn("vacancy_url_slug_mismatch", f["validation_flags"])

    def test_agreeing_url_slug_fills_position_count(self):
        f = _fields_url("মোট পদসংখ্যা: ১৫৫", url="https://biddabari.com/job-circular-details/parliament-job-circular-2026-28-categories-155-posts")
        self.assertEqual(f["position_count"], 28)
        self.assertNotIn("vacancy_url_slug_mismatch", f["validation_flags"])

    def test_plain_posts_slug_agreeing_with_vacancy_is_quiet(self):
        f = _fields_url("মোট পদসংখ্যা: ১৩৮", url="https://web.livemcq.com/blog/biwta-job-circular-2026-138-posts")
        self.assertNotIn("vacancy_url_slug_mismatch", f["validation_flags"])
