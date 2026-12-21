"""Request/response models for the chapters and lessons of a course (UC-16)."""

from __future__ import annotations

import enum
import uuid

from pydantic import ConfigDict, Field

from xlearn_core.common.db.models.content import ContentStatus, CourseStatus, LessonType
from xlearn_core.common.schemas import ApiModel, ContentTitle


class LessonContentState(enum.StrEnum):
    READY = "READY"
    EMPTY = "EMPTY"  # no text, video or slides
    PROCESSING = "PROCESSING"  # the video or slide file is still being prepared
    FAILED = "FAILED"  # it could not be read
    NO_QUESTIONS = "NO_QUESTIONS"


class AuthoringOutlineLesson(ApiModel):
    id: uuid.UUID
    title: str
    type: LessonType
    status: ContentStatus
    is_required: bool
    estimated_minutes: int | None
    prerequisite_lesson_id: uuid.UUID | None
    content_state: LessonContentState
    has_unpublished_changes: bool
    question_count: int | None
    slide_count: int | None
    time_limit_minutes: int | None
    max_attempts: int | None
    has_learners: bool


class AuthoringModule(ApiModel):
    id: uuid.UUID
    title: str
    is_default: bool
    lessons: list[AuthoringOutlineLesson]


class ArchivedLesson(AuthoringOutlineLesson):
    module_id: uuid.UUID
    module_title: str


class AuthoringOutline(ApiModel):
    course_id: uuid.UUID
    course_title: str
    course_status: CourseStatus
    modules: list[AuthoringModule]
    archived_lessons: list[ArchivedLesson]


class LessonEntry(ApiModel):
    """A lesson of the course by its id, or a new one with an id made by the client."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    title: ContentTitle | None = None
    type: LessonType | None = None


class ModuleEntry(ApiModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    title: ContentTitle
    lessons: list[LessonEntry] = Field(max_length=1000)


class OutlineInput(ApiModel):
    """The chapters and lessons wanted, in order; what is left out is deleted or archived."""

    model_config = ConfigDict(extra="forbid")

    modules: list[ModuleEntry] = Field(max_length=500)
