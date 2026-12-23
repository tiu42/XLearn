"""Response models for tag Lessons (openapi/paths/lessons-media.yaml)."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from xlearn_core.common.attachments import AttachmentView
from xlearn_core.common.db.models.content import LessonType, QuizGradingMethod
from xlearn_core.common.db.models.learning import ProgressStatus
from xlearn_core.common.draft_checkpoints import CheckpointContent
from xlearn_core.common.schemas import ApiModel
from xlearn_core.common.video_checkpoints import CheckpointMarker


class VideoFormat(StrEnum):
    MP4 = "MP4"
    HLS = "HLS"  # not made: uploads become one MP4 (21/12/2026)


class CaptionCue(ApiModel):
    start_ms: int
    end_ms: int
    text: str


class VideoLearnerView(ApiModel):
    url: str
    format: VideoFormat
    duration_ms: int
    max_position_ms: int
    allow_seek_forward: bool
    checkpoints: list[CheckpointMarker]
    # Shown with the CC button; empty when the video has none.
    captions: list[CaptionCue]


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
    resume_position_ms: int | None
    video: VideoLearnerView | None
    # Files to download (UC-06 2a); downloading never counts towards completion.
    attachments: list[AttachmentView]
    # Signed address per image of the body, by mediaId (the body keeps ids only).
    image_urls: dict[str, str]


class SlideLearnerView(ApiModel):
    position: int
    image_url: str
    title: str | None
    text_content: str


class SlideDeckLearnerView(ApiModel):
    lesson_id: uuid.UUID
    slides: list[SlideLearnerView]


class QuizPreview(ApiModel):
    """The settings of a quiz as its page tells learners; the questions are not shown."""

    question_count: int
    total_points: float
    pass_score: float
    time_limit_minutes: int | None
    max_attempts: int | None
    grading_method: QuizGradingMethod
    opens_at: datetime | None
    closes_at: datetime | None


class CheckpointQuestionPreview(ApiModel):
    """With its answers: the browser of the instructor asks and grades it."""

    checkpoint_id: uuid.UUID
    show_explanation: bool
    question: CheckpointContent


class LessonPreview(ApiModel):
    lesson: LessonLearnerView
    slides: list[SlideLearnerView]
    quiz: QuizPreview | None
    # One for each marker of the video.
    checkpoint_questions: list[CheckpointQuestionPreview]
