"""Request/response models for tag Courses (openapi/paths/courses.yaml)."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import Field

from xlearn_core.common.db.models.content import CourseLevel
from xlearn_core.common.db.models.learning import EnrollmentType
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
