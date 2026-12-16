"""Safe, read-only PDF validation for Teletalk notice attachments.

Only HTTPS URLs on the official Teletalk media host and under /media/notice_file/
are accepted. Downloads are bounded, redirects are revalidated, and no data is
written to Firestore or to local disk.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import certifi
import requests

HOST = "alljobs.teletalk.com.bd"
PATH_PREFIX = "/media/notice_file/"
MAX_PDF_BYTES = 15 * 1024 * 1024
MAX_REDIRECTS = 3
TIMEOUT = (5, 25)
USER_AGENT = "BDGovtJobTrackerBot/0.1 (Teletalk notice PDF validation)"


class TeletalkPDFError(RuntimeError):
    """Raised when a Teletalk notice PDF cannot be safely validated."""


@dataclass(frozen=True)
class ValidatedTeletalkPDF:
    url: str
    content_type: str
    size_bytes: int
    sha256: str
    content: bytes


def _allowed_pdf_url(url: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme.lower() == "https"
        and parsed.hostname is not None
        and parsed.hostname.lower().rstrip(".") == HOST
        and parsed.username is None
        and parsed.password is None
        and parsed.port in (None, 443)
        and parsed.path.startswith(PATH_PREFIX)
        and not any(part in (".", "..") for part in parsed.path.split("/"))
    )


def create_session() -> requests.Session:
    session = requests.Session()
    session.verify = certifi.where()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/pdf"})
    return session


def validate_teletalk_pdf(
    url: str,
    session: requests.Session | None = None,
    max_bytes: int = MAX_PDF_BYTES,
) -> ValidatedTeletalkPDF:
    """Download a bounded PDF in memory, verify its signature, and hash it."""
    if not _allowed_pdf_url(url):
        raise TeletalkPDFError("URL is not an allowed Teletalk notice PDF URL.")
    if max_bytes <= 0 or max_bytes > MAX_PDF_BYTES:
        raise ValueError(f"max_bytes must be between 1 and {MAX_PDF_BYTES}.")

    client = session or create_session()
    current = url

    for _ in range(MAX_REDIRECTS + 1):
        if not _allowed_pdf_url(current):
            raise TeletalkPDFError("Redirect left the official Teletalk notice PDF path.")
        response = client.get(
            current,
            timeout=TIMEOUT,
            stream=True,
            allow_redirects=False,
            headers={"User-Agent": USER_AGENT, "Accept": "application/pdf"},
        )
        if response.is_redirect or response.is_permanent_redirect:
            location = response.headers.get("Location")
            response.close()
            if not location:
                raise TeletalkPDFError("Redirect response has no Location header.")
            current = urljoin(current, location)
            continue

        try:
            response.raise_for_status()
            content_length = response.headers.get("Content-Length")
            if content_length:
                try:
                    if int(content_length) > max_bytes:
                        raise TeletalkPDFError("PDF exceeds the configured size limit.")
                except ValueError as exc:
                    raise TeletalkPDFError("Invalid Content-Length header.") from exc

            if response.status_code == 206:
                content_range = response.headers.get("Content-Range", "")
                match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range.strip())
                if not match or int(match.group(1)) != 0 or int(match.group(2)) + 1 != int(match.group(3)):
                    raise TeletalkPDFError("Server returned an incomplete partial PDF.")

            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise TeletalkPDFError("PDF exceeds the configured size limit.")
                chunks.append(chunk)

            content = b"".join(chunks)
            if not content.startswith(b"%PDF-"):
                raise TeletalkPDFError("Downloaded file does not have a valid PDF signature.")

            return ValidatedTeletalkPDF(
                url=response.url or current,
                content_type=response.headers.get("Content-Type", "").split(";")[0].lower(),
                size_bytes=len(content),
                sha256=hashlib.sha256(content).hexdigest(),
                content=content,
            )
        finally:
            response.close()

    raise TeletalkPDFError("Too many redirects while fetching the Teletalk PDF.")
