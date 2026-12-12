"""Discover likely circular/notice links from explicitly allowlisted official sites.

This module only discovers and downloads documents. It does not write to Firestore,
publish circulars, or interpret document contents.
"""
from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urljoin, urlparse, urldefrag

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

USER_AGENT = "BDGovtJobTrackerBot/0.1 (+official notice discovery; contact: project maintainer)"
REQUEST_TIMEOUT = (5, 20)
MAX_PAGE_BYTES = 2 * 1024 * 1024
MAX_DOCUMENT_BYTES = 15 * 1024 * 1024
MAX_REDIRECTS = 4
MAX_LINKS_PER_PAGE = 250
NOTICE_TERMS = (
    "নিয়োগ", "নিয়োগ", "চাকরি", "circular", "recruitment", "notice",
    "নোটিশ", "পরীক্ষা", "exam", "admit", "সংশোধনী", "result", "ফলাফল",
)


class SourceScanError(RuntimeError):
    """Raised when a source page or document cannot be safely processed."""


@dataclass(frozen=True)
class DiscoveredDocument:
    source_id: str
    url: str
    title: str
    document_type: str


@dataclass(frozen=True)
class DownloadedDocument:
    url: str
    content_type: str
    content: bytes
    sha256: str


def _allowed_url(url: str, allowed_domains: Iterable[str]) -> bool:
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
        return False
    host = parsed.hostname.lower().rstrip(".")
    return any(host == domain.lower() or host.endswith("." + domain.lower()) for domain in allowed_domains)


def _get_limited(session: requests.Session, url: str, allowed_domains: list[str], limit: int):
    """GET with redirect validation and a hard response-size ceiling."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        if not _allowed_url(current, allowed_domains):
            raise SourceScanError(f"URL is outside the HTTPS source allowlist: {current}")
        response = session.get(
            current,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,*/*;q=0.5"},
            timeout=REQUEST_TIMEOUT,
            stream=True,
            allow_redirects=False,
        )
        if response.is_redirect or response.is_permanent_redirect:
            location = response.headers.get("Location")
            response.close()
            if not location:
                raise SourceScanError("Redirect response did not include a Location header.")
            current = urljoin(current, location)
            continue
        response.raise_for_status()
        content_length = response.headers.get("Content-Length")
        if content_length and int(content_length) > limit:
            response.close()
            raise SourceScanError(f"Response exceeds the {limit}-byte size limit.")
        chunks = []
        total = 0
        try:
            for chunk in response.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > limit:
                    raise SourceScanError(f"Response exceeds the {limit}-byte size limit.")
                chunks.append(chunk)
        finally:
            response.close()
        return response.url or current, response.headers.get("Content-Type", "").split(";")[0].lower(), b"".join(chunks)
    raise SourceScanError("Too many redirects while fetching official source.")


def _looks_like_notice(url: str, label: str) -> bool:
    parsed = urlparse(url)
    haystack = (parsed.path + " " + parsed.query + " " + label).lower()
    return parsed.path.lower().endswith(".pdf") or any(term.lower() in haystack for term in NOTICE_TERMS)


def scan_source(source: dict, session: requests.Session | None = None, delay_seconds: float = 0.5) -> list[DiscoveredDocument]:
    """Scan the configured discovery pages and return unique likely notice links."""
    if not source.get("enabled"):
        return []
    allowed = list(source.get("allowedDomains", []))
    if not allowed:
        raise SourceScanError("Source has no allowed domains.")
    client = session or requests.Session()
    found: dict[str, DiscoveredDocument] = {}

    for page_url in source.get("discoveryUrls", []):
        if not _allowed_url(page_url, allowed):
            logger.warning("Skipping non-allowlisted discovery URL for %s", source.get("id"))
            continue
        final_url, content_type, body = _get_limited(client, page_url, allowed, MAX_PAGE_BYTES)
        if content_type not in ("text/html", "application/xhtml+xml"):
            logger.info("Skipping non-HTML discovery page: %s", final_url)
            continue
        soup = BeautifulSoup(body, "html.parser")
        for anchor in soup.find_all("a", href=True)[:MAX_LINKS_PER_PAGE]:
            href = urljoin(final_url, anchor.get("href", "").strip())
            href, _fragment = urldefrag(href)
            title = " ".join(anchor.get_text(" ", strip=True).split())[:300]
            if not href or not _allowed_url(href, allowed) or not _looks_like_notice(href, title):
                continue
            document_type = "pdf" if urlparse(href).path.lower().endswith(".pdf") else "html"
            found.setdefault(href, DiscoveredDocument(source.get("id", ""), href, title or "Official notice", document_type))
        if delay_seconds:
            time.sleep(delay_seconds)
    return list(found.values())


def download_document(document: DiscoveredDocument, source: dict, session: requests.Session | None = None) -> DownloadedDocument:
    """Download a discovered PDF/HTML document safely and calculate its SHA-256."""
    allowed = list(source.get("allowedDomains", []))
    if document.source_id != source.get("id") or not _allowed_url(document.url, allowed):
        raise SourceScanError("Document does not belong to the supplied allowlisted source.")
    client = session or requests.Session()
    final_url, content_type, content = _get_limited(client, document.url, allowed, MAX_DOCUMENT_BYTES)
    if document.document_type == "pdf":
        if content_type != "application/pdf" and not content.startswith(b"%PDF-"):
            raise SourceScanError("Expected a PDF document but received a different content type.")
        if not content.startswith(b"%PDF-"):
            raise SourceScanError("Downloaded file does not have a valid PDF signature.")
    elif content_type not in ("text/html", "application/xhtml+xml"):
        raise SourceScanError("Expected an HTML notice document.")
    return DownloadedDocument(final_url, content_type, content, hashlib.sha256(content).hexdigest())
