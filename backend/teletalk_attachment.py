"""Safe classification and URL construction for Teletalk notice attachments."""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

MEDIA_BASE = "https://alljobs.teletalk.com.bd/media/"
ALLOWED_PREFIX = "notice_file/"
EXTENSION_TYPES = {
    ".pdf": "pdf",
    ".jpg": "image",
    ".jpeg": "image",
    ".png": "image",
}


@dataclass(frozen=True)
class TeletalkAttachment:
    url: str | None
    attachment_type: str


def classify_teletalk_attachment(value: object) -> TeletalkAttachment:
    """Return a safe media URL and type; unknown or unsafe paths are unsupported."""
    if not isinstance(value, str) or not value.strip():
        return TeletalkAttachment(None, "missing")

    path = value.strip().lstrip("/")
    parts = path.split("/")
    if (
        not path.startswith(ALLOWED_PREFIX)
        or any(part in ("", ".", "..") for part in parts)
        or "\\" in path
    ):
        return TeletalkAttachment(None, "unsupported")

    filename = parts[-1]
    dot = filename.rfind(".")
    extension = filename[dot:].lower() if dot >= 0 else ""
    attachment_type = EXTENSION_TYPES.get(extension, "unsupported")
    if attachment_type == "unsupported":
        return TeletalkAttachment(None, attachment_type)

    return TeletalkAttachment(
        MEDIA_BASE + quote(path, safe="/"),
        attachment_type,
    )
