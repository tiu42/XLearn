"""Request/response models for tag Exams (openapi/paths/exams.yaml). Nothing here calls AI."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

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
