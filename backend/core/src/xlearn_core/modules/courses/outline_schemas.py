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
    PROCESSING = "PROCESSING"  # the video is still being prepared
    FAILED = "FAILED"  # the video could not be read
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


class ArchivedLesson(ApiModel):
    id: uuid.UUID
    title: str
    type: LessonType
    module_title: str


class AuthoringOutline(ApiModel):
    course_id: uuid.UUID
    course_title: str
    course_status: CourseStatus
    modules: list[AuthoringModule]
    archived_lessons: list[ArchivedLesson]


class ModuleInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    title: ContentTitle


class LessonInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    title: ContentTitle
    type: LessonType


class CreatedLesson(ApiModel):
    id: uuid.UUID


class ModuleOrder(ApiModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    lesson_ids: list[uuid.UUID] = Field(max_length=2000)


class OutlineOrder(ApiModel):
    """Every chapter and every lesson of the course, once, in the order wanted."""

    model_config = ConfigDict(extra="forbid")

    modules: list[ModuleOrder] = Field(max_length=500)
