"""Request/response models for tag Courses (openapi/paths/courses.yaml)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import Field

from xlearn_core.common.attachments import AttachmentView
from xlearn_core.common.db.models.content import (
    CompletionRule,
    CourseLevel,
    LessonType,
    SelfEnrollScope,
)
from xlearn_core.common.db.models.learning import EnrollmentStatus, EnrollmentType, ProgressStatus
from xlearn_core.common.due import DueState
from xlearn_core.common.pagination import PageInfo
from xlearn_core.common.schemas import ApiModel


class CourseCard(ApiModel):
    id: uuid.UUID
    slug: str
    title: str
    short_description: str | None
    cover_url: str | None
    category_id: uuid.UUID
    level: CourseLevel
    estimated_minutes: int | None
    lesson_count: int
    instructor_names: list[str]
    enrolled: bool
    enrollment_type: EnrollmentType | None
    progress_pct: float | None = Field(ge=0, le=100)
    due_date: date | None
    due_state: DueState


class CatalogPage(ApiModel):
    items: list[CourseCard]
    page: PageInfo
    total_count: int


class CategoryOut(ApiModel):
    id: uuid.UUID
    parent_id: uuid.UUID | None
    name: str
    slug: str
    sort_order: int


class LessonOutline(ApiModel):
    id: uuid.UUID
    title: str
    type: LessonType
    is_required: bool
    is_draft: bool  # only in the instructor's preview (UC-15 step 5)
    estimated_minutes: int | None
    question_count: int | None  # QUIZ: its questions; VIDEO: its checkpoints
    progress_status: ProgressStatus | None
    locked: bool
    prerequisite_lesson_id: uuid.UUID | None


class ModuleOutline(ApiModel):
    id: uuid.UUID
    title: str
    is_default: bool
    lessons: list[LessonOutline]


class CourseInstructorRef(ApiModel):
    id: uuid.UUID
    full_name: str
    department_name: str | None


class CourseDetailEnrollment(ApiModel):
    id: uuid.UUID
    type: EnrollmentType
    status: EnrollmentStatus
    progress_pct: float = Field(ge=0, le=100)
    completed_lesson_count: int
    due_date: date | None
    due_state: DueState
    enrolled_at: datetime
    removed_at: datetime | None
    resume_lesson_id: uuid.UUID | None


class CourseDetail(ApiModel):
    id: uuid.UUID
    slug: str
    title: str
    short_description: str | None
    description: str | None
    cover_url: str | None
    level: CourseLevel
    estimated_minutes: int | None
    published_at: datetime | None
    self_enroll_enabled: bool
    self_enroll_scope: SelfEnrollScope
    can_self_enroll: bool
    completion_rule: CompletionRule
    issues_certificate: bool
    certificate_validity_months: int | None
    lesson_count: int
    quiz_count: int
    instructors: list[CourseInstructorRef]
    modules: list[ModuleOutline]
    enrollment: CourseDetailEnrollment | None
    # Files of the course (Figma 318:17999 "Tài liệu"); links only for whoever may open its
    # lessons, and in the preview.
    attachments: list[AttachmentView]
