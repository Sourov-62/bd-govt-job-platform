"""Read-only POC for collecting public Bangladesh job-circular pages.

The crawler checks each site's robots.txt, stays on explicitly allowlisted
hosts, applies request limits, and writes a local JSON report only. It never
writes to Firestore or publishes candidates.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser

import certifi
import requests
from bs4 import BeautifulSoup

LOGGER = logging.getLogger("secondary_source_poc")
USER_AGENT = "BDGovtJobTrackerBot/0.1"
TIMEOUT = (5, 20)
MAX_HTML_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 4
MAX_LINKS_PER_LISTING = 250
REQUEST_DELAY_SECONDS = 1.0

SOURCES: list[dict[str, Any]] = [
    {
        "id": "live_mcq",
        "name": "Live MCQ",
        "base_url": "https://web.livemcq.com",
        "allowed_hosts": ["web.livemcq.com", "livemcq.com"],
        "listing_urls": ["https://web.livemcq.com/blog/category/job-circular"],
        "article_path_prefixes": ["/blog/"],
        "excluded_path_prefixes": ["/blog/category/", "/blog/tag/", "/blog/author/"],
    },
    {
        "id": "bd_govt_notice",
        "name": "BD Govt Notice",
        "base_url": "https://bdgovtnotice.com",
        "allowed_hosts": ["bdgovtnotice.com", "www.bdgovtnotice.com"],
        "listing_urls": ["https://bdgovtnotice.com/"],
        "article_path_prefixes": ["/"],
        "excluded_path_prefixes": ["/category/", "/tag/", "/author/", "/page/", "/wp-", "/feed/"],
    },
    {
        "id": "biddabari",
        "name": "Biddabari",
        "base_url": "https://biddabari.com",
        "allowed_hosts": ["biddabari.com", "www.biddabari.com"],
        "listing_urls": ["https://biddabari.com/job-circular"],
        "article_path_prefixes": ["/job-circular-details/"],
        "excluded_path_prefixes": ["/public/", "/notice/"],
    },
]

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
DATE_PATTERN = re.compile(
    r"(?<!\d)(\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})(?!\d)"
)
TIME_PATTERN = re.compile(r"(\d{1,2}:\d{2})\s*(am|pm|টা|বিকাল|সকাল|দুপুর|রাত)?", re.I)


class POCError(RuntimeError):
    """Raised when a source cannot be fetched safely."""


@dataclass
class ListingItem:
    source_id: str
    source_name: str
    title: str
    listing_url: str
    detail_url: str | None
    listing_text: str
    listing_date: str | None = None


def create_session() -> requests.Session:
    session = requests.Session()
    session.verify = certifi.where()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml",
    })
    return session


def _host_allowed(url: str, allowed_hosts: list[str]) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return False
    host = parsed.hostname.lower().rstrip(".")
    return any(host == item or host.endswith("." + item) for item in allowed_hosts)


def _get_html(session: requests.Session, url: str, source: dict[str, Any]) -> tuple[str, str]:
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        if not _host_allowed(current, source["allowed_hosts"]):
            raise POCError(f"Blocked URL outside source allowlist: {current}")
        response = session.get(
            current,
            timeout=TIMEOUT,
            stream=True,
            allow_redirects=False,
        )
        if response.is_redirect or response.is_permanent_redirect:
            location = response.headers.get("Location")
            response.close()
            if not location:
                raise POCError("Redirect response had no Location header.")
            current = urljoin(current, location)
            continue
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";")[0].lower()
        if content_type not in {"text/html", "application/xhtml+xml"}:
            response.close()
            raise POCError(f"Expected HTML but received {content_type or 'unknown content type'}.")
        length = response.headers.get("Content-Length")
        if length and int(length) > MAX_HTML_BYTES:
            response.close()
            raise POCError("HTML page exceeds the configured size limit.")
        chunks: list[bytes] = []
        size = 0
        try:
            for chunk in response.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                size += len(chunk)
                if size > MAX_HTML_BYTES:
                    raise POCError("HTML page exceeds the configured size limit.")
                chunks.append(chunk)
            final_url = response.url or current
        finally:
            response.close()
        if not _host_allowed(final_url, source["allowed_hosts"]):
            raise POCError("Final response URL left the source allowlist.")
        return final_url, b"".join(chunks).decode("utf-8", errors="replace")
    raise POCError("Too many redirects.")


def _robots_allowed(session: requests.Session, url: str, source: dict[str, Any]) -> tuple[bool, str]:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        response = session.get(robots_url, timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException as exc:
        return False, f"robots.txt could not be checked: {exc}"
    if response.status_code == 404:
        return True, "robots.txt returned 404; no published rules found"
    if response.status_code != 200:
        return False, f"robots.txt returned HTTP {response.status_code}; failing closed"
    parser = RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(response.text.splitlines())
    allowed = parser.can_fetch(USER_AGENT, url)
    return allowed, "allowed by robots.txt" if allowed else "disallowed by robots.txt"


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _is_article_url(url: str, source: dict[str, Any]) -> bool:
    parsed = urlparse(url)
    path = parsed.path or "/"
    if not _host_allowed(url, source["allowed_hosts"]):
        return False
    if any(path.startswith(prefix) for prefix in source["excluded_path_prefixes"]):
        return False
    if source["id"] == "bd_govt_notice":
        return path != "/" and path.count("/") <= 2 and not path.endswith((".xml", ".jpg", ".png", ".pdf"))
    return any(path.startswith(prefix) for prefix in source["article_path_prefixes"])


def _listing_items(source: dict[str, Any], listing_url: str, html: str, limit: int) -> list[ListingItem]:
    soup = BeautifulSoup(html, "html.parser")
    found: dict[str, ListingItem] = {}

    for anchor in soup.find_all("a", href=True)[:MAX_LINKS_PER_LISTING]:
        raw_href = anchor.get("href", "").strip()
        absolute = urldefrag(urljoin(listing_url, raw_href))[0]
        if not _is_article_url(absolute, source):
            continue
        title = _clean_text(anchor.get_text(" ", strip=True))
        if not title:
            image = anchor.find("img", alt=True)
            title = _clean_text(image.get("alt", "")) if image else ""
        if len(title) < 8:
            continue
        # This homepage also links exam results and utility tools. Keep only
        # job-circular discovery cards in this read-only POC.
        if source["id"] == "bd_govt_notice":
            lowered = title.lower()
            excluded = ("calculator", "resizer", "ssc result", "hsc result",
                        "cv maker", "photo signature", "age calculator")
            positive = ("নিয়োগ", "নিয়োগ", "চাকরি", "job circular",
                        "job notice", "weekly job", "সাপ্তাহিক চাকরির")
            if any(term in lowered for term in excluded):
                continue
            if not any(term in lowered for term in positive):
                continue
        parent = anchor.find_parent(["article", "li", "div", "section"])
        context = _clean_text(parent.get_text(" ", strip=True)) if parent else title
        date_match = DATE_PATTERN.search(context.translate(BN_DIGITS))
        found.setdefault(absolute, ListingItem(
            source_id=source["id"],
            source_name=source["name"],
            title=title[:300],
            listing_url=listing_url,
            detail_url=absolute,
            listing_text=context[:1600],
            listing_date=date_match.group(1) if date_match else None,
        ))
        if len(found) >= limit:
            break

    # Some card-based pages expose a title but do not link the card to a detail
    # page. Keep those as listing-only observations rather than inventing URLs.
    if len(found) < limit:
        seen_titles = {item.title for item in found.values()}
        for heading in soup.find_all(["h2", "h3", "h4", "h5", "h6"]):
            title = _clean_text(heading.get_text(" ", strip=True))
            if len(title) < 10 or title in seen_titles:
                continue
            parent = heading.find_parent(["article", "li", "div", "section"])
            context = _clean_text(parent.get_text(" ", strip=True)) if parent else title
            date_match = DATE_PATTERN.search(context.translate(BN_DIGITS))
            found[f"listing-only:{len(found)}:{title}"] = ListingItem(
                source_id=source["id"],
                source_name=source["name"],
                title=title[:300],
                listing_url=listing_url,
                detail_url=None,
                listing_text=context[:1600],
                listing_date=date_match.group(1) if date_match else None,
            )
            seen_titles.add(title)
            if len(found) >= limit:
                break
    return list(found.values())[:limit]


def _normalise_date(raw: str) -> str | None:
    value = raw.translate(BN_DIGITS).strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def _labelled_date(text: str, labels: tuple[str, ...]) -> dict[str, str] | None:
    normal = text.translate(BN_DIGITS)
    for label in labels:
        pattern = re.compile(re.escape(label) + r"[^০-৯0-9]{0,35}" + DATE_PATTERN.pattern, re.I)
        match = pattern.search(normal)
        if match:
            date_value = _normalise_date(match.group(1))
            if date_value:
                return {"value": date_value, "evidence": normal[max(0, match.start()-45):match.end()+30][:180]}
    return None


def _extract_fields(text: str, title: str, source_url: str, soup: BeautifulSoup) -> dict[str, Any]:
    normal = text.translate(BN_DIGITS)
    published = _labelled_date(normal, ("প্রকাশের তারিখ", "প্রকাশিত", "published", "publication date"))
    start = _labelled_date(normal, ("আবেদন শুরু", "আবেদনের শুরুর তারিখ", "আবেদন শুরুর তারিখ", "application start"))
    deadline = _labelled_date(normal, ("আবেদনের শেষ", "আবেদনের শেষ তারিখ", "আবেদন শেষ", "শেষ তারিখ", "deadline", "last date"))

    vacancy = None
    vacancy_evidence = None
    vacancy_patterns = (
        r"(?:মোট\s*)?(?:পদসংখ্যা|পদ সংখ্যা|শূন্যপদ|শূন্য পদ|পদে|জনবল)\s*[:：\-]?\s*([0-9,]+)",
        r"([0-9,]+)\s*(?:টি\s*)?(?:পদ|জন)\b",
        r"(?:vacancies|posts|positions)\s*[:\-]?\s*([0-9,]+)",
    )
    for pattern in vacancy_patterns:
        match = re.search(pattern, normal, re.I)
        if match:
            try:
                candidate = int(match.group(1).replace(",", ""))
                if 0 < candidate < 100000:
                    vacancy = candidate
                    vacancy_evidence = match.group(0)[:160]
                    break
            except ValueError:
                pass

    grade = None
    grade_match = re.search(r"(?:গ্রেড|grade)\\s*[-ঃ:]?\\s*(\\d{1,2})(?:\\s*(?:থেকে|হতে|to|-)\\s*(\\d{1,2}))?", normal, re.I)
    if grade_match:
        first_grade = int(grade_match.group(1))
        second_grade = int(grade_match.group(2)) if grade_match.group(2) else None
        # Bangladesh National Pay Scale grades are 1-20. Reject unrelated
        # numbers such as police rank 32 or calculator values.
        if 1 <= first_grade <= 20 and (second_grade is None or 1 <= second_grade <= 20):
            grade = f"{first_grade}-{second_grade}" if second_grade else str(first_grade)
        else:
            grade_match = None

    organization = None
    org_match = re.search(r"(?:প্রতিষ্ঠান|সংস্থা|organization)\\s*[:：]\\s*([^\\n।|]{3,120})", text, re.I)
    if org_match:
        organization = _clean_text(org_match.group(1))[:160]
    if organization is None:
        # Use only an explicit recruiting-organization prefix in the title.
        title_prefix = re.split(r"নিয়োগ বিজ্ঞপ্তি|নিয়োগ বিজ্ঞপ্তি|Recruitment Circular|Job Circular", title, maxsplit=1, flags=re.I)[0]
        title_prefix = re.sub(r"^[\\d০-৯,\\s|:：-]*(?:পদে\\s*)?", "", title_prefix).strip(" |:-–")
        if 3 <= len(title_prefix) <= 100 and not re.search(r"\\b(?:job|circular|202[0-9])\\b", title_prefix, re.I):
            organization = title_prefix[:160]

    application_url = None
    attachments: list[str] = []
    for anchor in soup.find_all("a", href=True):
        href = urljoin(source_url, anchor.get("href", "").strip())
        parsed = urlparse(href)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            continue
        label = _clean_text(anchor.get_text(" ", strip=True)).lower()
        path_lower = parsed.path.lower()
        if path_lower.endswith((".pdf", ".jpg", ".jpeg", ".png")):
            if href not in attachments:
                attachments.append(href)
        host = parsed.hostname.lower()
        is_application_host = (
            host.endswith("teletalk.com.bd") or "erecruitment" in host or
            host.endswith("jobs.com.bd")
        )
        explicit_apply_label = any(term in label for term in ("apply", "application", "আবেদন"))
        if application_url is None and (is_application_host or explicit_apply_label):
            # Never mistake another article on the same discovery site for
            # the application portal.
            if host not in {"web.livemcq.com", "livemcq.com", "bdgovtnotice.com",
                            "www.bdgovtnotice.com", "biddabari.com", "www.biddabari.com"}:
                application_url = href

    evidence = {
        "publication_date": published,
        "application_start": start,
        "application_deadline": deadline,
        "vacancies": vacancy_evidence,
        "grade": grade_match.group(0) if grade_match else None,
    }
    return {
        "organization": organization,
        "publication_date": published["value"] if published else None,
        "application_start": start["value"] if start else None,
        "application_deadline": deadline["value"] if deadline else None,
        "vacancies": vacancy,
        "grade": grade,
        "application_url": application_url,
        "attachments": attachments[:20],
        "evidence": evidence,
    }


def _parse_detail(item: ListingItem, html: str, final_url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    title = _clean_text(heading.get_text(" ", strip=True)) if heading else item.title
    published = None
    time_tag = soup.find("time")
    if time_tag:
        published = time_tag.get("datetime") or _clean_text(time_tag.get_text(" ", strip=True))
    if not published:
        meta = soup.find("meta", attrs={"property": "article:published_time"})
        if meta:
            published = meta.get("content")

    content_node = (
        soup.select_one(".entry-content") or soup.select_one(".post-content") or
        soup.select_one(".blog-content") or soup.select_one("article") or
        soup.find("main") or soup.body or soup
    )
    body_text = content_node.get_text("\n", strip=True)
    body_text = body_text[:100000]
    fields = _extract_fields(body_text, title, final_url, content_node)
    if fields["publication_date"] is None and published:
        fields["publication_date"] = _normalise_date(published[:10]) or published[:30]
    return {
        **asdict(item),
        "title": title[:300],
        "detail_url": final_url,
        "published_at_raw": published,
        "detail_text_length": len(body_text),
        "detail_text_preview": body_text[:900],
        **fields,
        "fetch_status": "detail_fetched",
    }


def _normalise_title(value: str) -> str:
    value = value.lower().translate(BN_DIGITS)
    return re.sub(r"[\W_]+", "", value, flags=re.UNICODE)


def _duplicate_groups(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        key = _normalise_title(record.get("title", ""))
        if key:
            buckets.setdefault(key, []).append(record)
    return [
        {
            "matching_title": group[0].get("title"),
            "sources": [item.get("source_id") for item in group],
            "urls": [item.get("detail_url") or item.get("listing_url") for item in group],
        }
        for group in buckets.values() if len(group) > 1
    ]


def run_poc(limit: int = 10, session: requests.Session | None = None) -> dict[str, Any]:
    if limit < 1 or limit > 30:
        raise ValueError("limit must be between 1 and 30")
    client = session or create_session()
    records: list[dict[str, Any]] = []
    source_summaries: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for source in SOURCES:
        source_summary = {
            "source_id": source["id"],
            "source_name": source["name"],
            "listing_pages_checked": 0,
            "listing_items_found": 0,
            "detail_pages_fetched": 0,
            "listing_only_items": 0,
            "robots_status": [],
        }
        items: list[ListingItem] = []
        for listing_url in source["listing_urls"]:
            allowed, robots_message = _robots_allowed(client, listing_url, source)
            source_summary["robots_status"].append({"url": listing_url, "result": robots_message})
            if not allowed:
                errors.append({"source_id": source["id"], "url": listing_url, "error": robots_message})
                continue
            try:
                final_url, html = _get_html(client, listing_url, source)
                source_summary["listing_pages_checked"] += 1
                items.extend(_listing_items(source, final_url, html, limit))
            except (POCError, requests.RequestException, ValueError) as exc:
                errors.append({"source_id": source["id"], "url": listing_url, "error": str(exc)})
            time.sleep(REQUEST_DELAY_SECONDS)

        unique_items: list[ListingItem] = []
        seen: set[str] = set()
        for item in items:
            key = item.detail_url or item.title
            if key not in seen:
                unique_items.append(item)
                seen.add(key)
            if len(unique_items) >= limit:
                break

        source_summary["listing_items_found"] = len(unique_items)
        for item in unique_items:
            if not item.detail_url:
                source_summary["listing_only_items"] += 1
                records.append({
                    **asdict(item),
                    "fetch_status": "listing_only_no_detail_link",
                    "organization": None,
                    "publication_date": None,
                    "application_start": None,
                    "application_deadline": None,
                    "vacancies": None,
                    "grade": None,
                    "application_url": None,
                    "attachments": [],
                    "evidence": {},
                })
                continue

            allowed, robots_message = _robots_allowed(client, item.detail_url, source)
            if not allowed:
                errors.append({"source_id": source["id"], "url": item.detail_url, "error": robots_message})
                records.append({**asdict(item), "fetch_status": "detail_blocked_by_robots"})
                continue
            try:
                final_url, html = _get_html(client, item.detail_url, source)
                records.append(_parse_detail(item, html, final_url))
                source_summary["detail_pages_fetched"] += 1
            except (POCError, requests.RequestException, ValueError) as exc:
                errors.append({"source_id": source["id"], "url": item.detail_url, "error": str(exc)})
                records.append({**asdict(item), "fetch_status": "detail_fetch_failed", "error": str(exc)})
            time.sleep(REQUEST_DELAY_SECONDS)

        source_summaries.append(source_summary)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "read_only_no_firestore_writes",
        "requested_limit_per_source": limit,
        "sources": source_summaries,
        "total_records": len(records),
        "detail_pages_fetched": sum(x["detail_pages_fetched"] for x in source_summaries),
        "listing_only_records": sum(x["listing_only_items"] for x in source_summaries),
        "duplicate_groups": _duplicate_groups(records),
        "records": records,
        "errors": errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only POC for Live MCQ, BD Govt Notice and Biddabari")
    parser.add_argument("--limit", type=int, default=10, help="Maximum circulars per source (1-30)")
    parser.add_argument("--output", default="reports/secondary_source_poc.json", help="JSON report path")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    report = run_poc(limit=args.limit)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"POC complete: {report['total_records']} listing records")
    print(f"Detail pages fetched: {report['detail_pages_fetched']}")
    print(f"Listing-only records: {report['listing_only_records']}")
    print(f"Duplicate groups: {len(report['duplicate_groups'])}")
    print(f"Errors: {len(report['errors'])}")
    for summary in report["sources"]:
        print(
            f"- {summary['source_name']}: listings={summary['listing_items_found']}, "
            f"details={summary['detail_pages_fetched']}, listing_only={summary['listing_only_items']}"
        )
    print(f"JSON report: {output.resolve()}")
    print("Read-only mode: no Firestore writes or publishing.")


if __name__ == "__main__":
    main()
