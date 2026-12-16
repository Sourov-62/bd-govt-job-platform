"""Validated model for supplementary notices discovered from official sources."""
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class NoticeType(str, Enum):
    EXAM_DATE = "exam_date"
    ADMIT_CARD = "admit_card"
    SEAT_PLAN = "seat_plan"
    RESULT = "result"
    AMENDMENT = "amendment"
    OTHER = "other"


class NoticeCandidate(BaseModel):
    """Unverified notice candidate; never public until reviewed."""
    model_config = ConfigDict(extra="forbid")

    externalNoticeId: str = Field(min_length=1, max_length=120)
    relatedJobId: Optional[str] = Field(default=None, max_length=120)
    organization: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    noticeType: NoticeType = NoticeType.OTHER
    noticeDate: Optional[datetime] = None
    pdfUrl: Optional[HttpUrl] = None
    attachmentUrl: Optional[HttpUrl] = None
    attachmentType: Optional[str] = None
    sourceId: str = Field(min_length=1, max_length=120)
    sourceUrl: HttpUrl
    sourceDocumentHash: str = Field(min_length=64, max_length=64)
    classificationMethod: str = "source_flags"
    classificationConfidence: Optional[float] = Field(default=None, ge=0, le=1)
    publicationStatus: str = "pending_review"
    verificationStatus: str = "unverified"
