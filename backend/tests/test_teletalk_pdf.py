"""Tests for safe Teletalk PDF validation."""
import hashlib
import unittest
from unittest.mock import Mock

from teletalk_pdf import (
    TeletalkPDFError,
    _allowed_pdf_url,
    validate_teletalk_pdf,
)


VALID_URL = "https://alljobs.teletalk.com.bd/media/notice_file/sample.pdf"


def make_response(body=b"%PDF-1.4 sample", status=200, headers=None, url=VALID_URL):
    response = Mock()
    response.status_code = status
    response.url = url
    response.headers = {"Content-Type": "application/pdf", "Content-Length": str(len(body)), **(headers or {})}
    response.is_redirect = False
    response.is_permanent_redirect = False
    response.iter_content.return_value = [body]
    response.close = Mock()
    response.raise_for_status = Mock()
    return response


class TeletalkPDFTests(unittest.TestCase):
    def test_only_official_https_notice_media_urls_are_allowed(self):
        self.assertTrue(_allowed_pdf_url(VALID_URL))
        self.assertFalse(_allowed_pdf_url("http://alljobs.teletalk.com.bd/media/notice_file/a.pdf"))
        self.assertFalse(_allowed_pdf_url("https://alljobs.teletalk.com.bd.evil.test/media/notice_file/a.pdf"))
        self.assertFalse(_allowed_pdf_url("https://alljobs.teletalk.com.bd/notice_file/a.pdf"))
        self.assertFalse(_allowed_pdf_url("https://example.com/media/notice_file/a.pdf"))

    def test_valid_pdf_returns_size_and_sha256(self):
        body = b"%PDF-1.7 test document"
        response = make_response(body)
        session = Mock()
        session.get.return_value = response

        result = validate_teletalk_pdf(VALID_URL, session=session)

        self.assertEqual(result.size_bytes, len(body))
        self.assertEqual(result.sha256, hashlib.sha256(body).hexdigest())
        self.assertEqual(result.url, VALID_URL)
        response.close.assert_called_once()

    def test_rejects_non_pdf_response(self):
        response = make_response(b"<html>not a PDF</html>")
        session = Mock()
        session.get.return_value = response
        with self.assertRaises(TeletalkPDFError):
            validate_teletalk_pdf(VALID_URL, session=session)

    def test_rejects_oversized_content_length(self):
        response = make_response(b"%PDF-1.4", headers={"Content-Length": "100"})
        session = Mock()
        session.get.return_value = response
        with self.assertRaises(TeletalkPDFError):
            validate_teletalk_pdf(VALID_URL, session=session, max_bytes=50)

    def test_rejects_redirect_to_external_host(self):
        response = make_response()
        response.is_redirect = True
        response.headers = {"Location": "https://example.com/file.pdf"}
        session = Mock()
        session.get.return_value = response
        with self.assertRaises(TeletalkPDFError):
            validate_teletalk_pdf(VALID_URL, session=session)
        response.close.assert_called_once()

    def test_rejects_incomplete_partial_content(self):
        response = make_response(b"%PDF-1.4", status=206, headers={"Content-Range": "bytes 0-7/100"})
        session = Mock()
        session.get.return_value = response
        with self.assertRaises(TeletalkPDFError):
            validate_teletalk_pdf(VALID_URL, session=session)


if __name__ == "__main__":
    unittest.main()
