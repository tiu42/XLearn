"""SQLAlchemy models for schema content (7.3): the tables UC-02 needs so far."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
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
    title: Mapped[str] = mapped_column(String(250))
    short_description: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    cover_image_id: Mapped[uuid.UUID | None]  # FK comes with content.media_assets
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
    final_exam_id: Mapped[uuid.UUID | None]  # FK comes with exam.exams
    issues_certificate: Mapped[bool] = mapped_column(Boolean, server_default="false")
    certificate_validity_months: Mapped[int | None] = mapped_column(SmallInteger)
    duplicated_from_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.courses.id"))
    has_unpublished_changes: Mapped[bool] = mapped_column(Boolean, server_default="false")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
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
