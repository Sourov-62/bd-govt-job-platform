"""Read-only adapter for the public Alljobs by Teletalk JSON API.

This module fetches structured job and notice records and converts job records
into unverified CircularCandidate objects. It never writes to Firestore.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlencode, urlsplit

import certifi
import requests

from models.circular import CircularCandidate, CircularCategory

logger = logging.getLogger(__name__)

API_BASE = "https://alljobs.teletalk.com.bd/api/v1"
SOURCE_ID = "teletalk_alljobs"
PAGE_SIZE = 20
REQUEST_TIMEOUT = (5, 25)
MAX_PAGES = 100
USER_AGENT = "BDGovtJobTrackerBot/0.1 (+read-only public API client)"


class TeletalkAPIError(RuntimeError):
    """Raised when the Teletalk API response is invalid or unavailable."""


@dataclass
class TeletalkFetchResult:
    candidates: list[CircularCandidate]
    notices: list[dict[str, Any]]
    job_count_reported: int
    job_records_received: int
    notice_count_reported: int
    skipped_candidates: list[str]


def create_session() -> requests.Session:
    """Create a requests session using certifi, not machine-specific CA paths."""
    session = requests.Session()
    session.verify = certifi.where()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    })
    return session


def _request_json(session: requests.Session, path: str, params: dict[str, int]) -> dict[str, Any]:
    url = f"{API_BASE}/{path.lstrip('/')}"
    try:
        response = session.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise TeletalkAPIError(f"Teletalk API request failed for {url}: {exc}") from exc

    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise TeletalkAPIError(f"Unexpected Teletalk API response for {url}")
    return payload


def _records_and_count(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Read Teletalk's current envelope (count + govtJobs), with legacy fallbacks."""
    # Current Alljobs API response:
    # {"status": "success", "count": 419, "govtJobs": [{...}, ...]}
    records: Any = payload.get("govtJobs")
    count: Any = payload.get("count", 0)

    # Keep compatibility with older/nested response formats used by tests
    # and any future API version that changes its response envelope.
    if records is None:
        data = payload.get("data")
        if isinstance(data, dict):
            records = data.get("data", data.get("items", data.get("govtJobs", [])))
            count = data.get("count", data.get("total", count))
        elif isinstance(data, list):
            records = data
        else:
            records = payload.get("items", [])

    if not isinstance(records, list):
        raise TeletalkAPIError("API response did not contain a record list in 'govtJobs' or 'data'.")
    clean = [item for item in records if isinstance(item, dict)]
    try:
        total = int(count or 0)
    except (TypeError, ValueError):
        total = 0
    return clean, total


def fetch_all_pages(
    session: requests.Session,
    endpoint: str,
    *,
    max_pages: int = MAX_PAGES,
) -> tuple[list[dict[str, Any]], int]:
    """Fetch all pages, deduplicating by job_id (or id as fallback)."""
    if max_pages < 1:
        raise ValueError("max_pages must be at least 1")

    unique: dict[str, dict[str, Any]] = {}
    reported_total = 0

    for page in range(1, max_pages + 1):
        payload = _request_json(session, endpoint, {"page": page, "limit": PAGE_SIZE})
        records, total = _records_and_count(payload)
        if page == 1:
            reported_total = total

        if not records:
            break

        for index, record in enumerate(records):
            key = str(record.get("job_id") or record.get("id") or f"page-{page}-row-{index}")
            unique.setdefault(key, record)

        # Stop only after the first-page total has been covered, or the API
        # returns a short page. If the count grows during the scan, keep going.
        if reported_total and len(unique) >= reported_total and len(records) < PAGE_SIZE:
            break
        if len(records) < PAGE_SIZE:
            break
    else:
        logger.warning("Reached max_pages=%s while fetching %s", max_pages, endpoint)

    return list(unique.values()), reported_total


def _parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    if not candidate:
        return None
    try:
        return datetime.fromisoformat(candidate.replace("Z", "+00:00"))
    except ValueError:
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
            try:
                return datetime.strptime(candidate, fmt)
            except ValueError:
                continue
    return None


def _safe_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        return int(value) if value >= 0 and value.is_integer() else None
    if isinstance(value, str):
        digits = re.sub(r"[^0-9]", "", value)
        if digits:
            try:
                return int(digits)
            except ValueError:
                return None
    return None


def _organization_key(organization: dict[str, Any], organization_id: Any) -> str:
    raw = str(
        organization.get("short_name")
        or organization.get("name")
        or organization_id
        or "unknown"
    ).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-") or "unknown"
    return f"teletalk-{slug}"[:120]


def _safe_application_url(value: Any) -> str | None:
    """Return a valid absolute HTTP(S) URL; keep non-URL source values out of URL fields."""
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    if not candidate:
        return None
    try:
        parsed = urlsplit(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        return candidate
    except ValueError:
        return None


def build_candidate(record: dict[str, Any]) -> CircularCandidate:
    """Map only facts present in the structured job record; unknowns stay None."""
    organization = record.get("job_utilities_govtorganization") or {}
    if not isinstance(organization, dict):
        organization = {}

    organization_name = (
        organization.get("name_bn")
        or organization.get("name")
        or "Organization not specified"
    )
    post_title = record.get("job_title_bn") or record.get("job_title") or "Post not specified"
    vacancy = None if record.get("vacancy_not_specific") else _safe_int(record.get("vacancy"))

    # Hash the exact normalized source record to support deduplication/change checks.
    canonical = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    record_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    return CircularCandidate(
        organization=str(organization_name)[:200],
        organizationKey=_organization_key(organization, record.get("organization_id")),
        postTitle=str(post_title)[:200],
        category=CircularCategory.OTHER,
        grade=None,
        vacancies=vacancy,
        releaseDate=_parse_datetime(record.get("published_date")),
        applyStartDate=None,
        applyDeadline=_parse_datetime(record.get("deadline_date")),
        applicationUrl=_safe_application_url(record.get("application_site")),
        circularPdfUrl=None,
        sourceId=SOURCE_ID,
        sourceUrl=f"{API_BASE}/govt-jobs/list?page=1&limit={PAGE_SIZE}",
        sourceDocumentHash=record_hash,
        examType=None,
        examDate=None,
        syllabus=None,
        syllabusStatus="not_announced",
        extractionMethod="teletalk_api",
        extractionConfidence=0.98,
    )


def fetch_teletalk_records(
    session: requests.Session | None = None,
    *,
    max_pages: int = MAX_PAGES,
) -> TeletalkFetchResult:
    """Fetch job records and supplementary notices without persisting anything."""
    client = session or create_session()
    jobs, job_total = fetch_all_pages(client, "govt-jobs/list", max_pages=max_pages)
    notice_records, notice_total = fetch_all_pages(
        client, "govt-jobs/notice-list", max_pages=max_pages
    )

    candidates: list[CircularCandidate] = []
    skipped: list[str] = []
    for record in jobs:
        try:
            candidates.append(build_candidate(record))
        except Exception as exc:
            identifier = record.get("job_id") or record.get("id") or "unknown"
            skipped.append(f"{identifier}: {exc}")
            logger.warning("Skipping invalid Teletalk record %s: %s", identifier, exc)

    return TeletalkFetchResult(
        candidates=candidates,
        notices=notice_records,
        job_count_reported=job_total,
        job_records_received=len(jobs),
        notice_count_reported=notice_total,
        skipped_candidates=skipped,
    )
