"""Request/response models for tag Exams (openapi/paths/exams.yaml). Nothing here calls AI."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from xlearn_core.common.db.models.exam import ExamAttemptStatus
from xlearn_core.common.pagination import PageInfo
from xlearn_core.common.schemas import ApiModel


class ExamState(StrEnum):
    """Where an exam is in its life, from open_at and close_at alone (20/12/2026)."""

    UPCOMING = "UPCOMING"  # not open yet, or not scheduled
    ONGOING = "ONGOING"
    ENDED = "ENDED"


class MyExamRow(ApiModel):
    id: uuid.UUID
    title: str
    course_code: str | None
    state: ExamState
    open_at: datetime | None
    close_at: datetime | None
    duration_minutes: int  # extra minutes granted to the learner included
    question_count: int
    max_attempts: int  # extra attempts granted to the learner included
    attempts_used: int


class ExamStateCounts(ApiModel):
    all: int
    upcoming: int
    ongoing: int
    ended: int


class MyExamsPage(ApiModel):
    items: list[MyExamRow]
    page: PageInfo
    total_count: int
    counts: ExamStateCounts


class ExamStartAction(StrEnum):
    START = "START"
    RESUME = "RESUME"  # an attempt is in progress (UC-11 4b)
    BLOCKED = "BLOCKED"


class ExamStartBlockedReason(StrEnum):
    """Why "Bắt đầu" is locked (UC-10 3a)."""

    NOT_OPEN = "NOT_OPEN"
    CLOSED = "CLOSED"
    NO_ATTEMPTS_LEFT = "NO_ATTEMPTS_LEFT"


class ExamStart(ApiModel):
    action: ExamStartAction
    reason: ExamStartBlockedReason | None


class MyExamAttempt(ApiModel):
    id: uuid.UUID
    attempt_no: int
    status: ExamAttemptStatus
    started_at: datetime
    submitted_at: datetime | None
    # Null until the instructor publishes the results (UC-12 2b).
    score: float | None
    max_score: float | None
    passed: bool | None


class ExamLearnerView(ApiModel):
    """SCR-L20 (UC-10): the rules of an exam, the way in and the learner's attempts."""

    id: uuid.UUID
    title: str
    description: str | None
    state: ExamState
    course_code: str | None
    course_title: str | None
    open_at: datetime | None
    close_at: datetime | None
    duration_minutes: int  # extra minutes granted to the learner included
    question_count: int
    max_attempts: int  # extra attempts granted to the learner included
    attempts_used: int
    require_seb: bool
    start: ExamStart
    active_attempt_id: uuid.UUID | None
    results_published: bool
    my_attempts: list[MyExamAttempt]
    server_now: datetime
