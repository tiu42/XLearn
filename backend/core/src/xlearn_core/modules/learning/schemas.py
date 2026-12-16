"""Request/response models for tag Enrollment & Progress (openapi/paths/learning.yaml)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import Field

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
