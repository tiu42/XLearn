"""Response models for tag Lessons (openapi/paths/lessons-media.yaml)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from xlearn_core.common.db.models.content import LessonType
from xlearn_core.common.db.models.learning import ProgressStatus
from xlearn_core.common.schemas import ApiModel


class LessonLearnerView(ApiModel):
    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    type: LessonType
    body: dict[str, Any] | None
    updated_at: datetime | None
    progress_status: ProgressStatus
    resume_block_index: int | None
    resume_slide_no: int | None


class SlideLearnerView(ApiModel):
    position: int
    image_url: str
    title: str | None
    text_content: str
    speaker_notes: str | None


class SlideDeckLearnerView(ApiModel):
    lesson_id: uuid.UUID
    slides: list[SlideLearnerView]
