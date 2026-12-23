"""Request/response models for editing one lesson (UC-16, openapi/paths/lessons-media.yaml)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Self

from pydantic import ConfigDict, Field, model_validator

from xlearn_core.common.attachments import MAX_ATTACHMENTS, AttachmentItem, AttachmentView
from xlearn_core.common.db.models.content import ContentStatus, LessonType, SlideDeckStatus
from xlearn_core.common.draft_checkpoints import CheckpointContent, DraftCheckpoint
from xlearn_core.common.draft_quiz import QuizDraft
from xlearn_core.common.media import MediaAssetView
from xlearn_core.common.schemas import ApiModel, ContentTitle
from xlearn_core.modules.quizzes.authoring_schemas import AuthoringQuiz


class AuthoringCheckpoint(ApiModel):
    id: uuid.UUID
    at_ms: int
    show_explanation: bool
    allow_skip: bool
    question_id: uuid.UUID | None  # None: a new question, not in the bank yet
    question: CheckpointContent
    is_edited: bool  # its text is not the one the bank has
    is_usable: bool  # False: retired or for exams only, so learners do not get it
    other_uses: int


class CheckpointQuestionChoice(ApiModel):
    question_id: uuid.UUID
    question: CheckpointContent
    uses: int


class TopicOption(ApiModel):
    id: uuid.UUID
    name: str


class CheckpointQuestionChoices(ApiModel):
    items: list[CheckpointQuestionChoice]
    total_count: int
    topics: list[TopicOption]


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
    checkpoints: list[AuthoringCheckpoint]
    quiz: AuthoringQuiz | None
    attachments: list[AttachmentView]
    # Signed address per image of the body, by mediaId.
    image_urls: dict[str, str]
    updated_at: datetime


class LessonImage(ApiModel):
    media_id: uuid.UUID
    url: str
    width: int
    height: int


class LessonAttachmentsInput(ApiModel):
    """The whole ordered list (UC-16 step 2)."""

    model_config = ConfigDict(extra="forbid")

    items: list[AttachmentItem] = Field(max_length=MAX_ATTACHMENTS)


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
    checkpoints: list[DraftCheckpoint] | None = None  # the whole list
    quiz: QuizDraft | None = None  # settings and questions

    @model_validator(mode="after")
    def _null_only_where_allowed(self) -> Self:
        for name in self.model_fields_set - {"estimated_minutes", "prerequisite_lesson_id"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class LessonSlidesInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    media_id: uuid.UUID


class AuthoringSlide(ApiModel):
    position: int
    image_url: str
    text_content: str
    speaker_notes: str | None  # only for instructors (Q-59)


class AuthoringSlideDeck(ApiModel):
    id: uuid.UUID
    version: int
    status: SlideDeckStatus
    source: MediaAssetView | None  # the uploaded file
    slides: list[AuthoringSlide]  # empty until it has been processed


class PublishedSlideDeck(ApiModel):
    id: uuid.UUID
    version: int
    original_filename: str | None
    slide_count: int


class LessonSlides(ApiModel):
    deck: AuthoringSlideDeck | None  # the newest: the draft, else what learners have
    published: PublishedSlideDeck | None
