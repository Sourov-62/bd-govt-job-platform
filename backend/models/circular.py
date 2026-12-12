"""Validated data model for extracted government job circulars.

This model validates candidate data before any trusted backend write.
Unknown official facts must remain None; do not infer dates or syllabus.
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class CircularCategory(str, Enum):
    NINTH_TENTH = "9th-10th"
    BANK = "Bank"
    PETROBANGLA = "Petrobangla"
    BCS_NON_CADRE = "BCS-NonCadre"
    OTHER = "Other"


class PublicationStatus(str, Enum):
    PENDING_REVIEW = "pending_review"
    PUBLISHED = "published"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class VerificationStatus(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    NEEDS_CORRECTION = "needs_correction"


class CircularCandidate(BaseModel):
    """A parser result. New candidates are always pending review/unverified."""

    model_config = ConfigDict(extra="forbid")

    organization: str = Field(min_length=1, max_length=200)
    organizationKey: str = Field(min_length=1, max_length=120)
    postTitle: str = Field(min_length=1, max_length=200)
    category: CircularCategory = CircularCategory.OTHER
    grade: Optional[str] = Field(default=None, max_length=100)
    vacancies: Optional[int] = Field(default=None, ge=0)
    salaryMin: Optional[int] = Field(default=None, ge=0)
    salaryMax: Optional[int] = Field(default=None, ge=0)
    releaseDate: Optional[datetime] = None
    applyStartDate: Optional[datetime] = None
    applyDeadline: Optional[datetime] = None
    applicationUrl: Optional[HttpUrl] = None
    circularPdfUrl: Optional[HttpUrl] = None
    sourceId: str = Field(min_length=1, max_length=120)
    sourceUrl: HttpUrl
    sourceDocumentHash: str = Field(min_length=64, max_length=64)
    examType: Optional[str] = Field(default=None, max_length=200)
    examDate: Optional[datetime] = None
    syllabus: Optional[str] = Field(default=None, max_length=20000)
    syllabusStatus: str = "not_announced"
    publicationStatus: PublicationStatus = PublicationStatus.PENDING_REVIEW
    verificationStatus: VerificationStatus = VerificationStatus.UNVERIFIED
    extractionMethod: str = "rule_based"
    extractionConfidence: Optional[float] = Field(default=None, ge=0, le=1)

