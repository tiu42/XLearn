"""Request/response models for managing courses (UC-15, openapi/paths/courses.yaml)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import AfterValidator, ConfigDict, Field, StringConstraints, model_validator

from xlearn_core.common.attachments import MAX_ATTACHMENTS, AttachmentItem, AttachmentView
from xlearn_core.common.db.models.content import (
    CompletionRule,
    CourseLevel,
    CourseStatus,
    PublishRequestStatus,
    SelfEnrollScope,
)
from xlearn_core.common.db.models.exam import ExamStatus
from xlearn_core.common.instructors import (
    AuthoringInstructor,
    CourseRole,
)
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

# What only the owner may change: who may join, and the certificate (22/12/2026).
OWNER_FIELDS = frozenset(
    {
        "self_enroll_enabled",
        "self_enroll_scope",
        "department_ids",
        "issues_certificate",
        "certificate_validity_months",
    }
)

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
    my_role: CourseRole | None
    awaiting_approval: bool


class CourseStatusCounts(ApiModel):
    all: int
    published: int
    draft: int
    archived: int
    # Courses with a request to publish waiting, whatever their status.
    awaiting_approval: int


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


class PersonRef(ApiModel):
    id: uuid.UUID
    full_name: str


class PublishRequestView(ApiModel):
    id: uuid.UUID
    status: PublishRequestStatus
    requested_by: PersonRef
    requested_at: datetime
    note: str | None
    decided_by: PersonRef | None
    decided_at: datetime | None
    decision_note: str | None


Note = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=1000), AfterValidator(_no_nul)
]


class PublishRequestInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    note: Note | None = None


class PublishRejectInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    note: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=1000),
        AfterValidator(_no_nul),
    ]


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
    my_role: CourseRole
    # The latest request to publish, whatever became of it; null when none was ever made.
    publish_request: PublishRequestView | None
    # Files of the course (Figma 318:17999 "Tài liệu"), reaching learners as soon as saved.
    attachments: list[AttachmentView]


class CourseAttachmentsInput(ApiModel):
    """The whole ordered list."""

    model_config = ConfigDict(extra="forbid")

    items: list[AttachmentItem] = Field(max_length=MAX_ATTACHMENTS)
