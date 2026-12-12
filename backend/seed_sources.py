"""Idempotently create/update the initial official source registry."""

import logging
from datetime import datetime, timezone

from config import get_firestore_client
from source_registry import OFFICIAL_SOURCES

logger = logging.getLogger(__name__)


def seed_sources() -> int:
    db = get_firestore_client()
    now = datetime.now(timezone.utc)

    for source in OFFICIAL_SOURCES:
        source_id = source["id"]
        payload = {
            **{key: value for key, value in source.items() if key != "id"},
            "updatedAt": now,
        }
        ref = db.collection("sources").document(source_id)
        snapshot = ref.get()
        if not snapshot.exists:
            payload["createdAt"] = now
        ref.set(payload, merge=True)
        logger.info("Source registry upserted: %s", source_id)

    return len(OFFICIAL_SOURCES)
