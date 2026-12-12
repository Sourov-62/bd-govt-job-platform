"""Unit tests for allowlist enforcement and notice discovery."""
import unittest
from unittest.mock import Mock

from source_scanner import (
    DiscoveredDocument,
    SourceScanError,
    _allowed_url,
    download_document,
    scan_source,
)


SOURCE = {
    "id": "bpsc_main",
    "enabled": True,
    "allowedDomains": ["bpsc.gov.bd"],
    "discoveryUrls": ["https://bpsc.gov.bd/notices"],
}


class ScannerTests(unittest.TestCase):
    def test_rejects_non_https_and_lookalike_domains(self):
        allowed = SOURCE["allowedDomains"]
        self.assertFalse(_allowed_url("http://bpsc.gov.bd/a.pdf", allowed))
        self.assertFalse(_allowed_url("https://bpsc.gov.bd.evil.test/a.pdf", allowed))
        self.assertTrue(_allowed_url("https://bpsc.gov.bd/a.pdf", allowed))
        self.assertTrue(_allowed_url("https://sub.bpsc.gov.bd/a.pdf", allowed))

    def test_discovers_notice_links_and_deduplicates(self):
        html = b"""<html><a href='/files/job-circular.pdf'>Recruitment Circular</a>
        <a href='/files/job-circular.pdf'>Download PDF</a>
        <a href='https://example.com/other.pdf'>External PDF</a>
        <a href='/about'>About</a></html>"""
        response = Mock()
        response.is_redirect = False
        response.is_permanent_redirect = False
        response.headers = {"Content-Type": "text/html", "Content-Length": str(len(html))}
        response.url = SOURCE["discoveryUrls"][0]
        response.iter_content.return_value = [html]
        response.close = Mock()
        session = Mock()
        session.get.return_value = response

        results = scan_source(SOURCE, session=session, delay_seconds=0)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].document_type, "pdf")
        self.assertIn("job-circular.pdf", results[0].url)

    def test_download_rejects_document_from_another_source(self):
        doc = DiscoveredDocument("other_source", "https://bpsc.gov.bd/a.pdf", "Notice", "pdf")
        with self.assertRaises(SourceScanError):
            download_document(doc, SOURCE, session=Mock())

    def test_download_requires_pdf_signature(self):
        doc = DiscoveredDocument("bpsc_main", "https://bpsc.gov.bd/a.pdf", "Notice", "pdf")
        response = Mock()
        response.is_redirect = False
        response.is_permanent_redirect = False
        response.headers = {"Content-Type": "application/pdf", "Content-Length": "5"}
        response.url = doc.url
        response.iter_content.return_value = [b"hello"]
        response.close = Mock()
        session = Mock()
        session.get.return_value = response
        with self.assertRaises(SourceScanError):
            download_document(doc, SOURCE, session=session)


if __name__ == "__main__":
    unittest.main()
