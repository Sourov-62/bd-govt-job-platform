"""Read-only conversion of Teletalk notice API records into notice candidates."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any
from urllib.parse import quote

from models.notice import NoticeCandidate, NoticeType

API_BASE = "https://alljobs.teletalk.com.bd/api/v1"
MEDIA_BASE = "https://alljobs.teletalk.com.bd/media/"
SOURCE_ID = "teletalk_alljobs"


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def _pdf_url(value: Any) -> str | None:
    """Build a media URL only for a relative notice_file path from the API."""
    if not isinstance(value, str):
        return None
    path = value.strip().lstrip("/")
    if not path.startswith("notice_file/") or ".." in path.split("/"):
        return None
    return MEDIA_BASE + quote(path, safe="/")


def _notice_type(record: dict[str, Any]) -> tuple[NoticeType, float]:
    # Only explicit source flags are treated as reliable classifications.
    if record.get("is_result") is True:
        return NoticeType.RESULT, 0.99
    if record.get("admit_card") is True:
        return NoticeType.ADMIT_CARD, 0.99
    return NoticeType.OTHER, 0.50


def build_notice_candidate(record: dict[str, Any]) -> NoticeCandidate:
    organization_data = record.get("job_utilities_govtorganization") or {}
    if not isinstance(organization_data, dict):
        organization_data = {}
    organization = (
        organization_data.get("name_bn")
        or organization_data.get("name")
        or "Organization not specified"
    )
    title = record.get("job_title_bn") or record.get("job_title") or "Title not specified"
    notice_type, confidence = _notice_type(record)
    canonical = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    notice_id = record.get("id") or record.get("job_id")
    if notice_id is None:
        raise ValueError("Notice record has no id or job_id")

    return NoticeCandidate(
        externalNoticeId=str(notice_id),
        relatedJobId=str(record.get("job_id")) if record.get("job_id") else None,
        organization=str(organization)[:200],
        title=str(title)[:300],
        noticeType=notice_type,
        noticeDate=_parse_datetime(record.get("published_date")),
        pdfUrl=_pdf_url(record.get("notice_upload")),
        sourceId=SOURCE_ID,
        sourceUrl=f"{API_BASE}/govt-jobs/notice-list?page=1&limit=20",
        sourceDocumentHash=digest,
        classificationMethod="teletalk_source_flags",
        classificationConfidence=confidence,
    )


def build_notice_candidates(records: list[dict[str, Any]]) -> list[NoticeCandidate]:
    """Build valid candidates; malformed individual records do not stop the batch."""
    candidates: list[NoticeCandidate] = []
    for record in records:
        try:
            candidates.append(build_notice_candidate(record))
        except Exception:
            # The caller may log aggregate counts; no invalid record is published.
            continue
    return candidates
