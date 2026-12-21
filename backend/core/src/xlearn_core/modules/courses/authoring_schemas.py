"""Request/response models for managing courses (UC-15, openapi/paths/courses.yaml)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import AfterValidator, ConfigDict, Field, StringConstraints, model_validator

from xlearn_core.common.db.models.content import (
    CompletionRule,
    CourseLevel,
    CourseStatus,
    SelfEnrollScope,
)
from xlearn_core.common.db.models.exam import ExamStatus
from xlearn_core.common.pagination import PageInfo
from xlearn_core.common.schemas import ApiModel


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("NUL characters are not allowed")  # PostgreSQL text cannot hold them
    return value


Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=250),
    AfterValidator(_no_nul),
]
Code = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{1,19}$"
    ),
]
ShortText = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=300), AfterValidator(_no_nul)
]
LongText = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=20_000), AfterValidator(_no_nul)
]

_NULLABLE = {
    "short_description",
    "description",
    "estimated_minutes",
    "final_exam_id",
    "certificate_validity_months",
}


class CoursePatch(ApiModel):
    """Only the fields sent change."""

    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    code: Code | None = None
    short_description: ShortText | None = None
    description: LongText | None = None
    category_id: uuid.UUID | None = None
    level: CourseLevel | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=100_000)
    self_enroll_enabled: bool | None = None
    self_enroll_scope: SelfEnrollScope | None = None
    department_ids: list[uuid.UUID] | None = Field(default=None, max_length=500)
    completion_rule: CompletionRule | None = None
    final_exam_id: uuid.UUID | None = None
    issues_certificate: bool | None = None
    certificate_validity_months: int | None = Field(default=None, ge=1, le=120)

    @model_validator(mode="after")
    def _null_only_where_allowed(self) -> Self:
        for name in self.model_fields_set - _NULLABLE:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class CourseInput(CoursePatch):
    """Without a code the system gives one."""

    title: Title
    category_id: uuid.UUID


class AuthoringCourseRow(ApiModel):
    id: uuid.UUID
    code: str
    title: str
    cover_url: str | None
    category_name: str
    lesson_count: int
    status: CourseStatus
    has_unpublished_changes: bool
    self_enroll_enabled: bool
    learner_count: int
    assigned_count: int
    completed_pct: float | None = Field(ge=0, le=100)
    approved_question_count: int
    updated_at: datetime


class CourseStatusCounts(ApiModel):
    all: int
    published: int
    draft: int
    archived: int


class AuthoringCourseStats(ApiModel):
    published_count: int
    unpublished_changes_count: int
    draft_count: int
    active_learner_count: int
    active_assigned_count: int
    completed_pct: float | None = Field(ge=0, le=100)


class AuthoringCoursesPage(ApiModel):
    items: list[AuthoringCourseRow]
    page: PageInfo
    total_count: int
    counts: CourseStatusCounts
    stats: AuthoringCourseStats


class CourseExamRef(ApiModel):
    id: uuid.UUID
    title: str
    status: ExamStatus


class AuthoringInstructor(ApiModel):
    id: uuid.UUID
    full_name: str
    email: str
    department_name: str | None
    is_owner: bool


class InstructorInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    is_owner: bool


class InstructorsInput(ApiModel):
    """Everyone who teaches the course from now on, exactly one of them the owner."""

    model_config = ConfigDict(extra="forbid")

    instructors: list[InstructorInput] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def _one_owner(self) -> Self:
        if len({i.user_id for i in self.instructors}) != len(self.instructors):
            raise ValueError("an instructor must not repeat")
        if sum(i.is_owner for i in self.instructors) != 1:
            raise ValueError("exactly one instructor owns the course")
        return self


class CourseDuplicateInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    include_question_bank: bool = False


class AuthoringCourse(ApiModel):
    id: uuid.UUID
    slug: str
    code: str
    title: str
    short_description: str | None
    description: str | None
    cover_url: str | None
    category_id: uuid.UUID
    level: CourseLevel
    estimated_minutes: int | None
    status: CourseStatus
    has_unpublished_changes: bool
    published_at: datetime | None
    updated_at: datetime
    self_enroll_enabled: bool
    self_enroll_scope: SelfEnrollScope
    department_ids: list[uuid.UUID]
    completion_rule: CompletionRule
    final_exam_id: uuid.UUID | None
    exams: list[CourseExamRef]
    issues_certificate: bool
    certificate_validity_months: int | None
    instructors: list[AuthoringInstructor]
    can_manage_instructors: bool
    approved_question_count: int
    learner_count: int
    can_delete: bool
