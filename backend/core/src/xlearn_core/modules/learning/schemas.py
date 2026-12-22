"""Request/response models for tag Enrollment & Progress (openapi/paths/learning.yaml)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import ConfigDict, Field, StringConstraints, model_validator

from xlearn_core.common.certificates import CertificateState
from xlearn_core.common.db.models.content import CourseLevel
from xlearn_core.common.db.models.learning import EnrollmentStatus, EnrollmentType, ProgressStatus
from xlearn_core.common.due import DueState
from xlearn_core.common.pagination import PageInfo
from xlearn_core.common.schemas import ApiModel


class EnrollmentOut(ApiModel):
    id: uuid.UUID
    course_id: uuid.UUID
    type: EnrollmentType
    status: EnrollmentStatus
    due_date: date | None
    progress_pct: float = Field(ge=0, le=100)
    last_lesson_id: uuid.UUID | None
    enrolled_at: datetime
    completed_at: datetime | None


class EnrollmentRow(ApiModel):
    id: uuid.UUID
    course_id: uuid.UUID
    course_slug: str
    course_title: str
    cover_url: str | None
    level: CourseLevel
    instructor_names: list[str]
    type: EnrollmentType
    status: EnrollmentStatus
    learning_status: ProgressStatus
    due_date: date | None
    due_state: DueState
    progress_pct: float = Field(ge=0, le=100)
    lesson_count: int
    completed_lesson_count: int
    last_lesson_id: uuid.UUID | None
    enrolled_at: datetime
    completed_at: datetime | None


class LearningStatusCounts(ApiModel):
    all: int
    not_started: int
    in_progress: int
    completed: int


class MyEnrollmentsPage(ApiModel):
    items: list[EnrollmentRow]
    page: PageInfo
    total_count: int
    counts: LearningStatusCounts


class CertificateSource(StrEnum):
    COURSE = "COURSE"
    EXAM = "EXAM"


class MyCertificateRow(ApiModel):
    id: uuid.UUID
    source: CertificateSource
    title: str
    course_id: uuid.UUID | None
    exam_id: uuid.UUID | None
    issued_at: datetime
    expires_at: datetime | None
    state: CertificateState


class CertificateStateCounts(ApiModel):
    all: int
    active: int
    expiring: int
    expired: int


class MyCertificatesPage(ApiModel):
    items: list[MyCertificateRow]
    page: PageInfo
    total_count: int
    counts: CertificateStateCounts


class CertificateCourse(ApiModel):
    """The course a certificate was given for, as it is now."""

    id: uuid.UUID
    slug: str
    title: str
    # The holder's enrollment; None if it is gone.
    progress_pct: float | None = Field(ge=0, le=100)


class CertificateExam(ApiModel):
    """The exam a certificate was given for and the attempt that passed it."""

    id: uuid.UUID
    title: str
    attempt_id: uuid.UUID
    submitted_at: datetime | None
    # None unless the results are published.
    score: float | None
    max_score: float | None


class CertificateLayoutView(ApiModel):
    """The company-wide layout the certificate is printed with (UC-22 step 6)."""

    company_name: str | None
    signer_name: str | None
    signer_title: str | None
    logo_url: str | None
    signature_url: str | None


class CertificateRevocation(ApiModel):
    at: datetime
    reason: str | None


class CertificateDetail(ApiModel):
    id: uuid.UUID
    source: CertificateSource
    title: str
    holder_name: str
    verification_code: str
    issued_at: datetime
    expires_at: datetime | None
    state: CertificateState
    course: CertificateCourse | None
    exam: CertificateExam | None
    layout: CertificateLayoutView
    revoked: CertificateRevocation | None = None  # only an admin opens a revoked one
    can_manage: bool = False  # may revoke and renew it (owner of the course/exam, admin)


class VerificationResult(StrEnum):
    VALID = "VALID"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"


class CertificateVerification(ApiModel):
    result: VerificationResult
    holder_name: str
    source: CertificateSource
    title: str
    issued_at: datetime
    expires_at: datetime | None


class LearningEventType(StrEnum):
    LESSON_OPEN = "LESSON_OPEN"
    TEXT_PROGRESS = "TEXT_PROGRESS"
    TEXT_SCROLL_END = "TEXT_SCROLL_END"
    SLIDE_VIEW = "SLIDE_VIEW"
    VIDEO_PROGRESS = "VIDEO_PROGRESS"


# 24 hours: longer than any lesson video.
MAX_VIDEO_MS = 86_400_000


class PlayedRange(ApiModel):
    """[fromMs, toMs) of a video played without skipping."""

    from_ms: int = Field(ge=0, le=MAX_VIDEO_MS)
    to_ms: int = Field(ge=0, le=MAX_VIDEO_MS)

    @model_validator(mode="after")
    def _forwards(self) -> Self:
        if self.to_ms <= self.from_ms:
            raise ValueError("toMs must be after fromMs")
        return self


class LearningEvent(ApiModel):
    client_event_id: uuid.UUID
    lesson_id: uuid.UUID
    type: LearningEventType
    block_index: int | None = Field(default=None, ge=0, le=100_000)
    slide_no: int | None = Field(default=None, ge=1, le=1_000)
    position_ms: int | None = Field(default=None, ge=0, le=MAX_VIDEO_MS)
    played: list[PlayedRange] | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def _progress_has_a_position(self) -> Self:
        if self.type == LearningEventType.TEXT_PROGRESS and self.block_index is None:
            raise ValueError("blockIndex is required for TEXT_PROGRESS")
        if self.type == LearningEventType.SLIDE_VIEW and self.slide_no is None:
            raise ValueError("slideNo is required for SLIDE_VIEW")
        if self.type == LearningEventType.VIDEO_PROGRESS and self.position_ms is None:
            raise ValueError("positionMs is required for VIDEO_PROGRESS")
        return self


class LearningEventBatch(ApiModel):
    events: list[LearningEvent] = Field(min_length=1, max_length=100)


class RejectedEvent(ApiModel):
    client_event_id: uuid.UUID
    code: str


class LessonProgressOut(ApiModel):
    lesson_id: uuid.UUID
    status: ProgressStatus


class LearningEventResult(ApiModel):
    accepted: int
    rejected: list[RejectedEvent]
    lessons: list[LessonProgressOut]


# --- UC-22 step 6: the company-wide certificate layout ------------------------------------

_LayoutText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class CertificateImage(ApiModel):
    id: uuid.UUID
    url: str


class CertificateSettingsOut(ApiModel):
    id: uuid.UUID | None  # None until the first save
    company_name: str | None
    signer_name: str | None
    signer_title: str | None
    logo: CertificateImage | None
    signature: CertificateImage | None
    updated_at: datetime | None


class CertificateSettingsInput(ApiModel):
    """The whole layout; empty fields print nothing ("Khôi phục mặc định" sends none)."""

    model_config = ConfigDict(extra="forbid")

    company_name: _LayoutText | None = None
    signer_name: _LayoutText | None = None
    signer_title: _LayoutText | None = None
    logo_image_id: uuid.UUID | None = None
    signature_image_id: uuid.UUID | None = None
