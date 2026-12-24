"""SQLAlchemy models for schema content (7.3): the tables built so far."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from xlearn_core.common.db.models.core import pg_enum
from xlearn_shared.db_base import Base


class CourseStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class ContentStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class CourseLevel(enum.StrEnum):
    BASIC = "BASIC"
    INTERMEDIATE = "INTERMEDIATE"
    ADVANCED = "ADVANCED"


class SelfEnrollScope(enum.StrEnum):
    COMPANY = "COMPANY"
    DEPARTMENTS = "DEPARTMENTS"


class CompletionRule(enum.StrEnum):
    ALL_LESSONS = "ALL_LESSONS"
    PASS_EXAM = "PASS_EXAM"
    ALL_LESSONS_AND_EXAM = "ALL_LESSONS_AND_EXAM"


class LessonType(enum.StrEnum):
    VIDEO = "VIDEO"
    TEXT = "TEXT"
    SLIDES = "SLIDES"
    QUIZ = "QUIZ"


class MediaKind(enum.StrEnum):
    VIDEO = "VIDEO"
    IMAGE = "IMAGE"
    DOCUMENT = "DOCUMENT"
    ATTACHMENT = "ATTACHMENT"  # a file learners download, never processed


class MediaStatus(enum.StrEnum):
    UPLOADING = "UPLOADING"
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"


class TranscriptStatus(enum.StrEnum):
    AUTO = "AUTO"  # speech-to-text (Phase 3)
    EDITED = "EDITED"
    UPLOADED = "UPLOADED"  # a WebVTT/SRT file given by the instructor


class ResourceKind(enum.StrEnum):
    MAIN_VIDEO = "MAIN_VIDEO"
    ATTACHMENT = "ATTACHMENT"
    LINK = "LINK"


class SlideDeckStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    ACCEPTED = "ACCEPTED"
    SUPERSEDED = "SUPERSEDED"


class SlideLayout(enum.StrEnum):
    TITLE = "TITLE"
    BULLETS = "BULLETS"
    TWO_COLUMN = "TWO_COLUMN"
    IMAGE_CAPTION = "IMAGE_CAPTION"
    QUOTE = "QUOTE"


class QuizGradingMethod(enum.StrEnum):
    HIGHEST = "HIGHEST"
    AVERAGE = "AVERAGE"
    FIRST = "FIRST"
    LAST = "LAST"


class QuizReviewPolicy(enum.StrEnum):
    AFTER_SUBMIT = "AFTER_SUBMIT"
    AFTER_CLOSE = "AFTER_CLOSE"  # only the score until the quiz closes (UC-08 5b)
    NEVER = "NEVER"  # only the score (UC-08 5c)


class QuizSlotKind(enum.StrEnum):
    QUESTION = "QUESTION"
    RANDOM = "RANDOM"


class CheckpointStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    REMOVED = "REMOVED"  # removed once someone had answered it; the answers stay (UC-16 2b)


class Category(Base):
    """Tree of at most 2 levels (4.7)."""

    __tablename__ = "categories"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.categories.id"))
    name: Mapped[str] = mapped_column(String(150))
    slug: Mapped[str] = mapped_column(String(160))
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0")


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(160))
    # Short name, like Moodle's: ATTT-101 (A–Z, 0–9, "-"); the exam list labels courses by it.
    code: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(250))
    short_description: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    cover_image_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.media_assets.id"))
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.categories.id"))
    level: Mapped[CourseLevel] = mapped_column(
        pg_enum(CourseLevel, "course_level", "content"), server_default=CourseLevel.BASIC.value
    )
    estimated_minutes: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[CourseStatus] = mapped_column(
        pg_enum(CourseStatus, "course_status", "content"), server_default=CourseStatus.DRAFT.value
    )
    self_enroll_enabled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    self_enroll_scope: Mapped[SelfEnrollScope] = mapped_column(
        pg_enum(SelfEnrollScope, "self_enroll_scope", "content"),
        server_default=SelfEnrollScope.COMPANY.value,
    )
    completion_rule: Mapped[CompletionRule] = mapped_column(
        pg_enum(CompletionRule, "completion_rule", "content"),
        server_default=CompletionRule.ALL_LESSONS.value,
    )
    # FK to exam.exams in the database; not declared here, so content models load without exam.
    final_exam_id: Mapped[uuid.UUID | None]
    issues_certificate: Mapped[bool] = mapped_column(Boolean, server_default="false")
    certificate_validity_months: Mapped[int | None] = mapped_column(SmallInteger)
    duplicated_from_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.courses.id"))
    has_unpublished_changes: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Newer than what learners have, waiting for the next publishing; null when nothing is
    # (24/12/2026): the chapters and lessons (common/draft_outline.py), and the fields of the
    # information that changed (common/draft_info.py).
    draft_outline: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    draft_info: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Soft delete (UC-15 6c); a deleted course is ARCHIVED too.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CourseTag(Base):
    __tablename__ = "course_tags"
    __table_args__ = {"schema": "content"}

    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.courses.id"), primary_key=True)
    tag_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.tags.id"), primary_key=True)


class CourseDepartment(Base):
    """Used only when self_enroll_scope = DEPARTMENTS (Q-13)."""

    __tablename__ = "course_departments"
    __table_args__ = {"schema": "content"}

    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.courses.id"), primary_key=True)
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.departments.id"), primary_key=True
    )


class CourseInstructor(Base):
    __tablename__ = "course_instructors"
    __table_args__ = {"schema": "content"}

    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.courses.id"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"), primary_key=True)
    is_owner: Mapped[bool] = mapped_column(Boolean, server_default="false")
    assigned_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PublishRequestStatus(enum.StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class CoursePublishRequest(Base):
    """An instructor asks the owner of the course to publish it (22/12/2026). At most one
    PENDING per course; while it is pending the content of the course cannot change."""

    __tablename__ = "course_publish_requests"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.courses.id"))
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    note: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[PublishRequestStatus] = mapped_column(
        pg_enum(PublishRequestStatus, "publish_request_status", "content"),
        server_default=PublishRequestStatus.PENDING.value,
    )
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(1000))


class Module(Base):
    __tablename__ = "modules"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.courses.id"))
    title: Mapped[str] = mapped_column(String(250))
    description: Mapped[str | None] = mapped_column(String(500))
    position: Mapped[int] = mapped_column(Integer)
    is_default: Mapped[bool] = mapped_column(Boolean, server_default="false")
    copied_from_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.modules.id"))
    status: Mapped[ContentStatus] = mapped_column(
        pg_enum(ContentStatus, "content_status", "content"),
        server_default=ContentStatus.DRAFT.value,
    )
    # Soft delete (UC-16 6a); what is deleted is ARCHIVED too.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Lesson(Base):
    __tablename__ = "lessons"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    module_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.modules.id"))
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.courses.id"))
    title: Mapped[str] = mapped_column(String(250))
    type: Mapped[LessonType] = mapped_column(pg_enum(LessonType, "lesson_type", "content"))
    position: Mapped[int] = mapped_column(Integer)
    status: Mapped[ContentStatus] = mapped_column(
        pg_enum(ContentStatus, "content_status", "content"),
        server_default=ContentStatus.DRAFT.value,
    )
    is_required: Mapped[bool] = mapped_column(Boolean, server_default="true")
    estimated_minutes: Mapped[int | None] = mapped_column(SmallInteger)
    prerequisite_lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content.lessons.id")
    )
    # use_alter: lessons and lesson_revisions point at each other.
    published_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content.lesson_revisions.id", use_alter=True)
    )
    draft_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content.lesson_revisions.id", use_alter=True)
    )
    # Video lessons: learners may skip ahead of what they have watched (UC-05 3a).
    allow_seek_forward: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Newer than what learners have (the MAIN_VIDEO resource and allow_seek_forward), waiting
    # for the next publishing; null when nothing is (UC-16 2a).
    draft_video_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.media_assets.id"))
    draft_allow_seek_forward: Mapped[bool | None] = mapped_column(Boolean)
    # The whole list of in-video questions as edited (common/draft_checkpoints.py).
    draft_checkpoints: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    # The quiz as edited, the same way (common/draft_quiz.py).
    draft_quiz: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # The whole list of attached files (common/attachments.py).
    draft_attachments: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    # Soft delete (UC-16 6a); what is deleted is ARCHIVED too.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class LessonRevision(Base):
    """Never changes after it is created; only published_at is stamped later."""

    __tablename__ = "lesson_revisions"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.lessons.id"))
    revision_no: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # ProseMirror JSON
    body_text: Mapped[str | None] = mapped_column(Text)
    ai_assisted: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Instructors and admins only (Q-16, UC-18).
    ai_char_ratio: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    source_annotations: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MediaAsset(Base):
    """A file in object storage (common/storage.py)."""

    __tablename__ = "media_assets"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    kind: Mapped[MediaKind] = mapped_column(pg_enum(MediaKind, "media_kind", "content"))
    storage_key: Mapped[str] = mapped_column(String(500))
    original_filename: Mapped[str | None] = mapped_column(String(300))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[MediaStatus] = mapped_column(
        pg_enum(MediaStatus, "media_status", "content"), server_default=MediaStatus.UPLOADING.value
    )
    hls_manifest_key: Mapped[str | None] = mapped_column(String(500))
    upload_id: Mapped[str | None] = mapped_column(String(500))  # while UPLOADING
    # What the Content Worker made to play; without it the original file is played.
    playback_key: Mapped[str | None] = mapped_column(String(500))
    processing_pct: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    processing_attempts: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    processing_lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(50))  # why it is FAILED
    checksum_sha256: Mapped[str | None] = mapped_column(CHAR(64))
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Resource(Base):
    """What a lesson plays or links to, or a file attached to a course or a lesson (exactly one
    of the two). A video lesson has exactly one MAIN_VIDEO (4.6)."""

    __tablename__ = "resources"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.lessons.id"))
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.courses.id"))
    kind: Mapped[ResourceKind] = mapped_column(pg_enum(ResourceKind, "resource_kind", "content"))
    media_asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.media_assets.id"))
    url: Mapped[str | None] = mapped_column(String(1000))  # LINK only
    title: Mapped[str | None] = mapped_column(String(250))
    position: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Transcript(Base):
    """The captions of a video file in one language (7.x); a duplicated course shares them."""

    __tablename__ = "transcripts"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    media_asset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.media_assets.id"))
    language: Mapped[str] = mapped_column(String(10), server_default="vi")
    status: Mapped[TranscriptStatus] = mapped_column(
        pg_enum(TranscriptStatus, "transcript_status", "content"), server_default="AUTO"
    )
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    stt_provider: Mapped[str | None] = mapped_column(String(50))
    source_filename: Mapped[str | None] = mapped_column(String(300))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TranscriptCue(Base):
    __tablename__ = "transcript_cues"
    __table_args__ = {"schema": "content"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    transcript_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.transcripts.id"))
    start_ms: Mapped[int] = mapped_column(Integer)
    end_ms: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class SlideDeck(Base):
    """One version of a lesson's slides. Learners see the ACCEPTED one; a lesson has at most one."""

    __tablename__ = "slide_decks"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.lessons.id"))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[SlideDeckStatus] = mapped_column(
        pg_enum(SlideDeckStatus, "slide_deck_status", "content"),
        server_default=SlideDeckStatus.DRAFT.value,
    )
    theme: Mapped[str] = mapped_column(String(50), server_default="xlearn-default")
    ai_assisted: Mapped[bool] = mapped_column(Boolean, server_default="false")
    generation_job_id: Mapped[uuid.UUID | None]  # FK comes with ai.ai_generation_jobs
    source_media_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content.media_assets.id")
    )
    video_media_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content.media_assets.id")
    )
    tts_voice: Mapped[str | None] = mapped_column(String(50))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    accepted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Slide(Base):
    """A page of a deck; positions start at 1. Learners see the image (Q-59)."""

    __tablename__ = "slides"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    deck_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.slide_decks.id"))
    position: Mapped[int] = mapped_column(SmallInteger)
    # Only slides the AI wrote have a layout and a body; pages of an uploaded file do not.
    layout: Mapped[SlideLayout | None] = mapped_column(
        pg_enum(SlideLayout, "slide_layout", "content")
    )
    title: Mapped[str | None] = mapped_column(String(250))
    body: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    text_content: Mapped[str | None] = mapped_column(Text)
    # For instructors and the voice of AI videos (UC-18); learners never get them.
    speaker_notes: Mapped[str | None] = mapped_column(Text)
    source_refs: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    image_media_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content.media_assets.id")
    )
    audio_media_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content.media_assets.id")
    )
    audio_hash: Mapped[str | None] = mapped_column(CHAR(64))
    audio_duration_ms: Mapped[int | None] = mapped_column(Integer)


class Topic(Base):
    """Classifies the questions of one bank, like a Moodle question category (4.7): a course's,
    or that of an exam without a course (one of the two)."""

    __tablename__ = "topics"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.courses.id"))
    exam_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("exam.exams.id"))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    copied_from_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.topics.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Quiz(Base):
    """The settings of a QUIZ lesson (UC-16 step 3). Question count and total points come
    from its slots."""

    __tablename__ = "quizzes"
    __table_args__ = {"schema": "content"}

    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.lessons.id"), primary_key=True)
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    time_limit_minutes: Mapped[int | None] = mapped_column(SmallInteger)
    max_attempts: Mapped[int | None] = mapped_column(SmallInteger)
    grading_method: Mapped[QuizGradingMethod] = mapped_column(
        pg_enum(QuizGradingMethod, "quiz_grading_method", "content"),
        server_default=QuizGradingMethod.HIGHEST.value,
    )
    # On the scale of the slots' total points; reaching it completes the lesson.
    pass_score: Mapped[Decimal] = mapped_column(Numeric(7, 2), server_default="0")
    shuffle_questions: Mapped[bool] = mapped_column(Boolean, server_default="false")
    shuffle_options: Mapped[bool] = mapped_column(Boolean, server_default="true")
    review_policy: Mapped[QuizReviewPolicy] = mapped_column(
        pg_enum(QuizReviewPolicy, "quiz_review_policy", "content"),
        server_default=QuizReviewPolicy.AFTER_SUBMIT.value,
    )
    review_show_correctness: Mapped[bool] = mapped_column(Boolean, server_default="true")
    review_show_answer: Mapped[bool] = mapped_column(Boolean, server_default="true")
    review_show_explanation: Mapped[bool] = mapped_column(Boolean, server_default="true")
    updated_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class QuizSlot(Base):
    """A fixed question, or one drawn at random from a topic when an attempt starts."""

    __tablename__ = "quiz_slots"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.quizzes.lesson_id"))
    position: Mapped[int] = mapped_column(SmallInteger)
    kind: Mapped[QuizSlotKind] = mapped_column(pg_enum(QuizSlotKind, "quiz_slot_kind", "content"))
    question_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("bank.questions.id"))
    topic_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.topics.id"))
    points: Mapped[Decimal] = mapped_column(Numeric(6, 2), server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VideoCheckpoint(Base):
    """A question at a fixed point of a video lesson, the same for every learner (UC-05, UC-16
    2b). Hidden from learners while its question is not APPROVED (UC-05 2b)."""

    __tablename__ = "video_checkpoints"
    __table_args__ = {"schema": "content"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.lessons.id"))
    at_ms: Mapped[int] = mapped_column(Integer)
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank.questions.id"))
    show_explanation: Mapped[bool] = mapped_column(Boolean, server_default="true")
    # False: the question must be answered, and a seek ahead stops here (18/12/2026).
    allow_skip: Mapped[bool] = mapped_column(Boolean, server_default="true")
    status: Mapped[CheckpointStatus] = mapped_column(
        pg_enum(CheckpointStatus, "checkpoint_status", "content"),
        server_default=CheckpointStatus.ACTIVE.value,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
