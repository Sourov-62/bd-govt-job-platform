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


MONTHS = {
    "জানুয়ারি": 1, "জানুয়ারি": 1, "জানুয়ারী": 1, "জানুয়ারী": 1,
    "ফেব্রুয়ারি": 2, "ফেব্রুয়ারি": 2, "ফেব্রুয়ারী": 2, "ফেব্রুয়ারী": 2,
    "মার্চ": 3, "এপ্রিল": 4, "মে": 5, "জুন": 6, "জুলাই": 7,
    "আগস্ট": 8, "অগাস্ট": 8, "সেপ্টেম্বর": 9, "সেপ্টেম্বার": 9,
    "অক্টোবর": 10, "নভেম্বর": 11, "ডিসেম্বর": 12,
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}
_MONTH_PATTERN = "|".join(sorted((re.escape(x) for x in MONTHS), key=len, reverse=True))
_DATE_TOKEN_PATTERN = re.compile(
    rf"(?<!\d)(\d{{1,2}}[/-]\d{{1,2}}[/-]\d{{4}}|\d{{4}}[/-]\d{{1,2}}[/-]\d{{1,2}}|\d{{1,2}}\s+(?:{_MONTH_PATTERN})\.?(?:\s+\d{{4}})?)(?!\d)",
    re.I,
)


def _normalise_date(raw: str, default_year: int | None = None) -> str | None:
    value = raw.translate(BN_DIGITS).strip().replace(",", "").replace("ইং", "").strip(" .।")
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    match = re.fullmatch(r"(\d{1,2})\s+([^\s.]+)\.?(?:\s+(\d{4}))?", value, re.I)
    if match:
        month_name = match.group(2).lower()
        month = MONTHS.get(month_name)
        year = int(match.group(3)) if match.group(3) else default_year
        if month and year:
            try:
                return datetime(year, month, int(match.group(1))).date().isoformat()
            except ValueError:
                return None
    return None


def _date_tokens(text: str, default_year: int | None = None) -> list[dict[str, Any]]:
    normal = text.translate(BN_DIGITS)
    matches = list(_DATE_TOKEN_PATTERN.finditer(normal))
    results: list[dict[str, Any]] = []
    for index, match in enumerate(matches):
        raw = match.group(1)
        year = default_year
        explicit_year = re.search(r"\b(20\d{2})\b", raw)
        if explicit_year:
            year = int(explicit_year.group(1))
        elif index + 1 < len(matches):
            next_year = re.search(r"\b(20\d{2})\b", matches[index + 1].group(1))
            if next_year:
                year = int(next_year.group(1))
        value = _normalise_date(raw, year)
        if value and (not results or results[-1]["value"] != value):
            results.append({"value": value, "raw": raw, "pos": match.start(), "end": match.end()})
    # If a range crosses December -> January, the second date belongs to next year.
    if len(results) >= 2:
        first = datetime.fromisoformat(results[0]["value"])
        for item in results[1:]:
            current = datetime.fromisoformat(item["value"])
            if first.month == 12 and current.month == 1 and current.year == first.year:
                item["value"] = item["value"][:4] + "-01-" + item["value"][8:]
    return results


_AGE_WORD = re.compile(r"বয়স|\bage\b", re.I)
_AGE_AFTER = re.compile(r"\s*(?:ইং\s*)?তারিখে?[^,;।\n]{0,25}(?:বয়স|\bage\b)", re.I)
_FEE_WORD = re.compile(r"(?<![\w\u0980-\u09FF])(?:ফি|ফী|fees?)(?![\w\u0980-\u09FF])", re.I)
# "ফি জমার শেষ তারিখ", "পরীক্ষার ফি জমা দেওয়ার শেষ তারিখ", "fee payment deadline" ...
_FEE_LABEL = (
    r"(?<![\w\u0980-\u09FF])(?:পরীক্ষার\s+)?(?:আবেদন\s+)?(?:ফি|ফী|fees?)\s+"
    r"[^\n:：।.]{0,30}?(?:শেষ\s*তারিখ|deadline|last\s*date)"
)
_FEE_LABEL_RE = re.compile(_FEE_LABEL, re.I)
FEE_KEY = "__fee__"


def _drop_non_application_dates(text: str, tokens: list[dict[str, Any]],
                                drop: tuple[str, ...] = ("age", "fee")) -> list[dict[str, Any]]:
    """Remove dates whose own clause says they are an age cutoff or a fee date."""
    normal = text.translate(BN_DIGITS)
    kept: list[dict[str, Any]] = []
    previous_end = 0
    for token in tokens:
        start, end = token.get("pos"), token.get("end")
        if start is None or end is None:
            kept.append(token)
            continue
        sentence_start = max(normal.rfind("।", 0, start), normal.rfind("\n", 0, start)) + 1
        before = re.split(r"[,;]", normal[max(sentence_start, previous_end):start])[-1]
        dropped = False
        if "age" in drop and (_AGE_WORD.search(before) or _AGE_AFTER.match(normal[end:end + 45])):
            dropped = True
        elif "fee" in drop and _FEE_WORD.search(before):
            dropped = True
        previous_end = end
        if not dropped:
            kept.append(token)
    return kept


def _labelled_dates(text: str, labels: tuple[str, ...], default_year: int | None = None) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    all_date_labels = (
        "প্রকাশের তারিখ", "বিজ্ঞপ্তি প্রকাশ", "প্রকাশিত", "published", "publication date",
        "অনলাইন আবেদন শুরু", "আবেদন শুরু", "আবেদনের শুরুর তারিখ", "আবেদন শুরুর তারিখ",
        "application start", "application begins", "অনলাইন আবেদন শেষ", "আবেদনের শেষ তারিখ",
        "আবেদনের শেষ", "আবেদন শেষ", "শেষ তারিখ", "deadline", "last date",
        "বয়সসীমা গণনার তারিখ", "বয়সসীমা গণনার তারিখ", "বয়স নির্ধারণের তারিখ",
        "বয়স নির্ধারণের তারিখ", "বয়স গণনার তারিখ", "বয়স গণনার তারিখ",
        "age calculation date", "age reckoning date",
        "বিজ্ঞপ্তির তারিখ", "বিজ্ঞপ্তি তারিখ", "circular date",
        "পরীক্ষার তারিখ", "লিখিত পরীক্ষার তারিখ", "exam date",
        "স্মারক নং", "স্মারক নম্বর",
    )
    # Match labels across the complete text, not only at line boundaries.
    # Some source pages flatten table rows into one line of text.
    ordered_labels = sorted(all_date_labels, key=len, reverse=True)
    label_pattern = re.compile(
        r"(?P<label>" + _FEE_LABEL + "|" + "|".join(re.escape(label) for label in ordered_labels) + r")(?=$|[\s:：-])",
        re.I,
    )
    matches = list(label_pattern.finditer(text))
    wanted = {label.casefold() for label in labels}
    for index, match in enumerate(matches):
        label_key = FEE_KEY if _FEE_LABEL_RE.fullmatch(match.group("label")) else match.group("label").casefold()
        if label_key not in wanted:
            continue
        segment_start = match.end()
        segment_end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        # Most labels precede their value. "প্রকাশিত" can occur either
        # before or after its date, so inspect only that sentence to avoid
        # accidentally treating later application/age-cutoff dates as publication.
        windows = [text[segment_start:segment_end].lstrip(" \t:：-")[:260]]
        if match.group("label").casefold() == "প্রকাশিত":
            sentence_start = max(
                text.rfind("।", 0, match.start()),
                text.rfind(".", 0, match.start()),
                text.rfind("\n", 0, match.start()),
            ) + 1
            sentence_ends = [
                position for position in (
                    text.find("।", match.end()),
                    text.find(".", match.end()),
                    text.find("\n", match.end()),
                ) if position != -1
            ]
            sentence_end = min(sentence_ends) if sentence_ends else len(text)
            sentence = text[sentence_start:sentence_end]
            windows = [sentence[-220:]]
        for window in windows:
            dates = _drop_non_application_dates(
                window, _date_tokens(window, default_year),
                () if label_key == FEE_KEY else ("age", "fee"),
            )
            evidence = (match.group("label") + ": " + window)[:220]
            for date in dates:
                if date["value"] not in {item["value"] for item in found}:
                    found.append({
                        "value": date["value"],
                        "evidence": evidence,
                        "raw": date["raw"],
                    })
    return found


_MEMO_RE = re.compile(
    r"(?:স্মারক\s*(?:নং|নম্বর)|memo(?:randum)?\s*(?:no\.?|number))"
    r"(?:(?!আবেদন|application)[^।]){0,160}?(?:তারিখ|date)\s*[:：\-ঃ]?\s*",
    re.I,
)


def _memorandum_date(text: str, default_year: int | None = None) -> dict[str, str] | None:
    """Date printed next to the circular's memorandum number, with its evidence."""
    for match in _MEMO_RE.finditer(text):
        tokens = _date_tokens(text[match.end():match.end() + 70], default_year)
        if tokens:
            end = match.end() + tokens[0]["end"]
            return {"value": tokens[0]["value"], "evidence": text[match.start():end][:220]}
    return None


_CATEGORY_VACANCY_RE = re.compile(
    r"([0-9,]+)\s*(?:টি\s*)?পদে(?:র)?\s*(?:মোট\s*)?([0-9,]+)\s*(?:জন|টি)", re.I,
)
_CATEGORY_WORD_RE = re.compile(
    r"([0-9,]+)\s*(?:টি\s*)?ক্যাটাগরি(?:তে|র|\s*পদে)?\s*(?:মোট\s*)?([0-9,]+)\s*(?:জন|টি|পদ)", re.I,
)


def _slug_vacancy(url: str) -> dict[str, int | None] | None:
    """Read counts explicitly embedded in a source URL slug."""
    path = urlparse(url).path.lower()
    both = re.search(r"(?<!\d)(\d{1,4})-categories-(\d{1,5})-posts", path)
    if both:
        return {"position_count": int(both.group(1)), "vacancies": int(both.group(2))}
    posts = re.search(r"(?<!\d)(\d{1,5})-posts(?![a-z])", path)
    if posts:
        return {"position_count": None, "vacancies": int(posts.group(1))}
    return None


def _category_vacancy(value: str) -> dict[str, Any] | None:
    """Parse position/category counts separately from total vacancies."""
    normal_value = value.translate(BN_DIGITS)
    match = _CATEGORY_VACANCY_RE.search(normal_value) or _CATEGORY_WORD_RE.search(normal_value)
    if not match:
        return None
    try:
        positions = int(match.group(1).replace(",", ""))
        vacancies = int(match.group(2).replace(",", ""))
    except ValueError:
        return None
    if 0 < positions <= vacancies < 100000:
        return {"position_count": positions, "vacancies": vacancies, "evidence": match.group(0)[:160]}
    return None


_POSITION_WORDS = (
    "সহকারী", "পরিচালক", "কর্মকর্তা", "প্রকৌশলী", "ইন্সট্রাক্টর", "ইন্সপেক্টর", "কনস্টেবল",
    "অফিসার", "অপারেটর", "সার্ভেয়ার", "ড্রাইভার", "পিয়ন", "নার্স", "টেকনিশিয়ান", "অফিস সহায়ক",
)
_NOT_ORGANIZATION_WORDS = re.compile(
    r"বয়স|যোগ্যতা|বেতন|শিক্ষাগত|অভিজ্ঞতা|টাকা|গ্রেড|আবেদন|পদে|জনের|জনকে|হতে হবে|\bage\b|\bsalary\b",
    re.I,
)


def _organization_rejection(candidate: str) -> str | None:
    """Why a candidate cannot be an organization name, or None when it looks plausible."""
    normal = candidate.translate(BN_DIGITS)
    if sum(ch.isdigit() for ch in normal) >= 4:
        return "digit_heavy"
    if _NOT_ORGANIZATION_WORDS.search(normal):
        return "eligibility_or_salary_text"
    separators = len(re.findall(r"[,،;|]", candidate))
    position_hits = sum(1 for word in _POSITION_WORDS if word in candidate)
    if position_hits >= 2 or (separators and position_hits) or separators >= 3:
        return "list_of_positions"
    return None


def _single_date(items: list[dict[str, str]]) -> dict[str, str] | None:
    return items[0] if len(items) == 1 else None


def _extract_fields(text: str, title: str, source_url: str, soup: BeautifulSoup) -> dict[str, Any]:
    normal = text.translate(BN_DIGITS)
    title_year_match = re.search(r"\b(20\d{2})\b", title.translate(BN_DIGITS))
    default_year = int(title_year_match.group(1)) if title_year_match else None

    published_dates = _labelled_dates(
        text, ("প্রকাশের তারিখ", "বিজ্ঞপ্তি প্রকাশ", "প্রকাশিত", "published", "publication date",
               "বিজ্ঞপ্তির তারিখ", "বিজ্ঞপ্তি তারিখ", "circular date"),
        default_year,
    )
    memorandum = _memorandum_date(text, default_year)
    start_dates = _labelled_dates(
        text, ("অনলাইন আবেদন শুরু", "আবেদন শুরু", "আবেদনের শুরুর তারিখ",
               "আবেদন শুরুর তারিখ", "application start", "application begins"),
        default_year,
    )
    deadline_dates = _labelled_dates(
        text, ("অনলাইন আবেদন শেষ", "আবেদনের শেষ তারিখ", "আবেদনের শেষ",
               "আবেদন শেষ", "শেষ তারিখ", "deadline", "last date"),
        default_year,
    )

    fee_dates = _labelled_dates(text, (FEE_KEY,), default_year)

    # Narrative ranges such as "আবেদন চলবে ৩০ নভেম্বর থেকে ২৭ ডিসেম্বর ২০২৬".
    if not start_dates or not deadline_dates:
        for line in text.splitlines():
            if re.search(r"আবেদন\s*(?:চলবে|করতে পারবেন|গ্রহণ করা হবে)", line):
                dates = _drop_non_application_dates(line, _date_tokens(line, default_year))
                if len(dates) >= 2:
                    if not start_dates:
                        start_dates = [{"value": dates[0]["value"], "raw": dates[0]["raw"], "evidence": line[:220]}]
                    if not deadline_dates:
                        deadline_dates = [{"value": dates[-1]["value"], "raw": dates[-1]["raw"], "evidence": line[:220]}]

    # A title year may safely fill a missing year only when the month/day itself is explicit.
    vacancy = None
    vacancy_breakdown: list[int] = []
    vacancy_evidence = None
    composite_patterns = (
        r"((?:\d{1,5}\s*\+\s*)+\d{1,5})\s*(?:জন|পদ)",
        r"((?:\d{1,5}\s*\+\s*)+\d{1,5})\s*(?:টি\s*)?(?:পদ|জন)",
    )
    for pattern in composite_patterns:
        match = re.search(pattern, normal, re.I)
        if match:
            parts = [int(x) for x in re.findall(r"\d+", match.group(1))]
            total = sum(parts)
            if 0 < total < 100000:
                vacancy = total
                vacancy_breakdown = parts
                vacancy_evidence = match.group(0)[:160]
                break
    body_category = _category_vacancy(text)
    title_category = _category_vacancy(title)
    position_count = None
    position_count_evidence = None
    if body_category or title_category:
        chosen = body_category or title_category
        position_count = chosen["position_count"]
        position_count_evidence = chosen["evidence"]
    if vacancy is None and body_category:
        vacancy = body_category["vacancies"]
        vacancy_breakdown = [vacancy]
        vacancy_evidence = body_category["evidence"]
    if vacancy is None:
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
                        vacancy_breakdown = [candidate]
                        break
                except ValueError:
                    pass

    title_vacancy = None
    title_match = re.search(r"([0-9,]+)\s*(?:টি\s*)?(?:পদ|জন)", title.translate(BN_DIGITS), re.I)
    if title_category:
        title_vacancy = title_category["vacancies"]
    elif title_match:
        title_vacancy = int(title_match.group(1).replace(",", ""))
    vacancy_from_title_only = False
    if vacancy is None and title_category:
        vacancy = title_category["vacancies"]
        vacancy_breakdown = [vacancy]
        vacancy_evidence = "title: " + title_category["evidence"]
        vacancy_from_title_only = True

    grade_values: list[int] = []
    grade_evidence: list[str] = []
    grade_pattern = re.compile(
        r"(?:গ্রেড|grade)\s*[-ঃ:]?\s*(\d{1,2})(?:\s*(?:থেকে|হতে|to|-)\s*(\d{1,2}))?",
        re.I,
    )
    for match in grade_pattern.finditer(normal):
        first = int(match.group(1))
        second = int(match.group(2)) if match.group(2) else None
        if not (1 <= first <= 20 and (second is None or 1 <= second <= 20)):
            continue
        values = list(range(min(first, second or first), max(first, second or first) + 1))
        for value in values:
            if value not in grade_values:
                grade_values.append(value)
        grade_evidence.append(match.group(0))
    # Bengali ordinal forms such as "নবম গ্রেড" are also explicit grade evidence.
    ordinal_grades = {
        "প্রথম": 1, "দ্বিতীয়": 2, "দ্বিতীয়": 2, "তৃতীয়": 3, "তৃতীয়": 3,
        "চতুর্থ": 4, "পঞ্চম": 5, "ষষ্ঠ": 6, "সপ্তম": 7, "অষ্টম": 8,
        "নবম": 9, "দশম": 10, "একাদশ": 11, "দ্বাদশ": 12, "ত্রয়োদশ": 13,
        "ত্রয়োদশ": 13, "চতুর্দশ": 14, "পঞ্চদশ": 15, "ষোড়শ": 16,
        "ষোড়শ": 16, "সপ্তদশ": 17, "অষ্টাদশ": 18, "ঊনবিংশ": 19, "বিংশ": 20,
    }
    for match in re.finditer(r"(প্রথম|দ্বিতীয়|দ্বিতীয়|তৃতীয়|তৃতীয়|চতুর্থ|পঞ্চম|ষষ্ঠ|সপ্তম|অষ্টম|নবম|দশম|একাদশ|দ্বাদশ|ত্রয়োদশ|ত্রয়োদশ|চতুর্দশ|পঞ্চদশ|ষোড়শ|ষোড়শ|সপ্তদশ|অষ্টাদশ|ঊনবিংশ|বিংশ)\s+গ্রেড", text):
        value = ordinal_grades[match.group(1)]
        if value not in grade_values:
            grade_values.append(value)
        grade_evidence.append(match.group(0))
    grade_values.sort()
    grade = str(grade_values[0]) if len(grade_values) == 1 else None

    organization = None
    organization_evidence = None
    organization_rejected = False
    organization_rejections: list[dict[str, str]] = []
    # WordPress tables often put the value on the line after the label.
    org_patterns = (
        r"(?:প্রতিষ্ঠান|নিয়োগকারী প্রতিষ্ঠান|নিয়োগকারী প্রতিষ্ঠান|সংস্থা|organization)\s*[:：]?\s*\n\s*([^\n।|]{3,120})",
        r"(?:প্রতিষ্ঠান|নিয়োগকারী প্রতিষ্ঠান|নিয়োগকারী প্রতিষ্ঠান|সংস্থা|organization)\s*[:：]\s*([^\n।|]{3,120})",
    )
    for pattern in org_patterns:
        org_match = re.search(pattern, text, re.I)
        if org_match:
            candidate = _clean_text(org_match.group(1)).strip(" :：-")
            if 3 <= len(candidate) <= 100:
                reason = _organization_rejection(candidate)
                if reason:
                    organization_rejected = True
                    organization_rejections.append({"candidate": candidate[:160], "reason": reason})
                    continue
                organization = candidate[:160]
                organization_evidence = org_match.group(0)[:220]
                break
    if organization is None:
        title_prefix = re.split(
            r"নিয়োগ(?:\s+বিজ্ঞপ্তি)?|নিয়োগ(?:\s+বিজ্ঞপ্তি)?|Recruitment Circular|Job Circular",
            title, maxsplit=1, flags=re.I,
        )[0]
        title_prefix = re.sub(r"^[\d০-৯,\s|:：-]*(?:পদে\s*)?", "", title_prefix).strip(" |:-–")
        title_prefix = re.split(r"[\d০-৯,]+\s*(?:টি\s*)?(?:পদ|জন)", title_prefix)[0].strip(" |:-–")
        title_prefix = re.sub(r"\s*(?:২০২\d|202\d).*?$", "", title_prefix).strip(" |:-–")
        if 3 <= len(title_prefix) <= 100:
            reason = _organization_rejection(title_prefix)
            if reason:
                organization_rejected = True
                organization_rejections.append({"candidate": title_prefix[:160], "reason": reason})
            else:
                organization = title_prefix[:160]
                organization_evidence = title[:220]

    application_url = None
    application_url_evidence = None
    attachments: list[str] = []
    discovery_hosts = {
        "web.livemcq.com", "livemcq.com", "bdgovtnotice.com",
        "www.bdgovtnotice.com", "biddabari.com", "www.biddabari.com",
    }
    for anchor in soup.find_all("a", href=True):
        href = urljoin(source_url, anchor.get("href", "").strip())
        parsed = urlparse(href)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            continue
        label = _clean_text(anchor.get_text(" ", strip=True)).lower()
        path_lower = parsed.path.lower()
        if path_lower.endswith((".pdf", ".jpg", ".jpeg", ".png")) and href not in attachments:
            attachments.append(href)
        host = parsed.hostname.lower()
        is_application_host = (
            host.endswith("teletalk.com.bd") or host == "erecruitment.bb.org.bd" or
            host.endswith(".jobs.com.bd")
        )
        explicit_apply_label = any(term in label for term in ("apply", "application", "আবেদন"))
        # Do not treat a generic organization homepage as an application portal.
        is_root_homepage = path_lower in {"", "/"}
        if (application_url is None and host not in discovery_hosts and
                (is_application_host or (explicit_apply_label and not is_root_homepage))):
            application_url = href
            application_url_evidence = {"label": label, "url": href}

    validation_flags: list[str] = []
    if title_vacancy is not None and vacancy is not None and title_vacancy != vacancy:
        validation_flags.append("vacancy_title_detail_mismatch")
    if bool(start_dates) != bool(deadline_dates) or (
        start_dates and deadline_dates and len(start_dates) != len(deadline_dates)
    ):
        validation_flags.append("application_period_count_mismatch")
    if len(grade_values) > 1:
        validation_flags.append("multiple_grade_values_review_required")
    complete_periods = {
        (start_dates[i]["value"], deadline_dates[i]["value"])
        for i in range(min(len(start_dates), len(deadline_dates)))
    }
    if len(complete_periods) >= 2 or len(published_dates) >= 2:
        validation_flags.append("composite_article_review_required")
    for i in range(min(len(start_dates), len(deadline_dates))):
        if start_dates[i]["value"] > deadline_dates[i]["value"]:
            validation_flags.append("application_period_inverted")
            break
    if len(start_dates) > 1 or len(deadline_dates) > 1:
        validation_flags.append("multiple_date_candidates_review_required")
    if (len(start_dates) == 1 and len(published_dates) == 1
            and start_dates[0]["value"] < published_dates[0]["value"]):
        validation_flags.append("application_start_before_publication")
    slug = _slug_vacancy(source_url)
    if slug and vacancy is not None and slug["vacancies"] != vacancy:
        validation_flags.append("vacancy_url_slug_mismatch")
    if slug and slug["position_count"] and position_count is None and slug["vacancies"] == vacancy:
        position_count = slug["position_count"]
        position_count_evidence = "url slug: " + urlparse(source_url).path[-80:]
    if organization_rejected:
        validation_flags.append("organization_candidate_rejected")
    if vacancy_from_title_only:
        validation_flags.append("vacancy_from_title_only")
    if memorandum and not published_dates:
        validation_flags.append("publication_date_unconfirmed_memorandum_only")

    review_reasons = list(validation_flags)
    if not start_dates and not deadline_dates:
        review_reasons.append("no_application_dates_found")

    evidence = {
        "publication_date": published_dates,
        "application_start": start_dates,
        "application_deadline": deadline_dates,
        "fee_payment_deadline": fee_dates,
        "memorandum_date": memorandum,
        "vacancies": vacancy_evidence,
        "position_count": position_count_evidence,
        "vacancy_breakdown": vacancy_breakdown,
        "title_vacancy": title_vacancy,
        "grade": grade_evidence,
        "organization": organization_evidence,
        "application_url": application_url_evidence,
    }
    return {
        "organization": organization,
        "publication_date": published_dates[0]["value"] if len(published_dates) == 1 else None,
        "publication_dates": [item["value"] for item in published_dates],
        "application_start": start_dates[0]["value"] if len(start_dates) == 1 else None,
        "application_deadline": deadline_dates[0]["value"] if len(deadline_dates) == 1 else None,
        "memorandum_date": memorandum["value"] if memorandum else None,
        "fee_payment_deadline": fee_dates[0]["value"] if len(fee_dates) == 1 else None,
        "fee_payment_deadlines": [item["value"] for item in fee_dates],
        "application_periods": [
            {"start": start_dates[i]["value"] if i < len(start_dates) else None,
             "deadline": deadline_dates[i]["value"] if i < len(deadline_dates) else None}
            for i in range(max(len(start_dates), len(deadline_dates)))
        ],
        "vacancies": vacancy,
        "position_count": position_count,
        "vacancy_breakdown": vacancy_breakdown,
        "grade": grade,
        "grades": grade_values,
        "application_url": application_url,
        "attachments": attachments[:20],
        "validation_flags": validation_flags,
        "review_reasons": review_reasons,
        "review_required": bool(review_reasons),
        "organization_rejections": organization_rejections,
        "evidence": evidence,
    }

_NOISE_SELECTORS = (
    "script", "style", "noscript", "nav", "aside", "form",
    '[id*="comment"]', '[class*="comment"]', '[id*="respond"]',
    '[class*="related"]', '[id*="related"]', ".post-navigation",
)


def _strip_noise(node: Any) -> None:
    """Remove comments, related-post blocks and page chrome before any text is read."""
    for selector in _NOISE_SELECTORS:
        for element in node.select(selector):
            try:
                element.decompose()
            except Exception:  # already removed together with a parent
                continue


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
    _strip_noise(content_node)
    body_text = content_node.get_text("\n", strip=True)
    body_text = body_text[:100000]
    fields = _extract_fields(body_text, title, final_url, content_node)
    source_post_date = _normalise_date(published[:10]) if published else None
    return {
        **asdict(item),
        "title": title[:300],
        "detail_url": final_url,
        "source_post_date": source_post_date,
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
