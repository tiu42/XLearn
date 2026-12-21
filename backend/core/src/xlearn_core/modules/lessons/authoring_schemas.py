"""Request/response models for editing one lesson (UC-16, openapi/paths/lessons-media.yaml)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Self

from pydantic import ConfigDict, Field, model_validator

from xlearn_core.common.db.models.content import ContentStatus, LessonType
from xlearn_core.common.media import MediaAssetView
from xlearn_core.common.schemas import ApiModel, ContentTitle


class AuthoringLesson(ApiModel):
    id: uuid.UUID
    course_id: uuid.UUID
    module_id: uuid.UUID
    title: str
    type: LessonType
    status: ContentStatus
    is_required: bool
    estimated_minutes: int | None
    prerequisite_lesson_id: uuid.UUID | None
    body: dict[str, Any] | None
    revision_no: int | None
    saved_at: datetime | None
    published_revision_no: int | None
    published_at: datetime | None
    allow_seek_forward: bool
    video: MediaAssetView | None
    published_video: MediaAssetView | None
    updated_at: datetime


class LessonVideoInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    media_id: uuid.UUID


class LessonPatch(ApiModel):
    """Only the fields sent change."""

    model_config = ConfigDict(extra="forbid")

    title: ContentTitle | None = None
    is_required: bool | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=10_000)
    prerequisite_lesson_id: uuid.UUID | None = None
    body: dict[str, Any] | None = None
    allow_seek_forward: bool | None = None

    @model_validator(mode="after")
    def _null_only_where_allowed(self) -> Self:
        for name in self.model_fields_set - {"estimated_minutes", "prerequisite_lesson_id"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self
