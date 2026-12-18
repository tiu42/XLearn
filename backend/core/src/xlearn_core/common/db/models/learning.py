"""SQLAlchemy models for schema learning (7.5): the tables UC-02 needs so far."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import INT4MULTIRANGE, Range
from sqlalchemy.orm import Mapped, mapped_column

from xlearn_core.common.db.models.core import pg_enum
from xlearn_shared.db_base import Base


class EnrollmentType(enum.StrEnum):
    SELF = "SELF"
    ASSIGNED = "ASSIGNED"


class EnrollmentStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    REMOVED = "REMOVED"


class ProgressStatus(enum.StrEnum):
    NOT_STARTED = "NOT_STARTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"


class Enrollment(Base):
    """At most one per user and course (UC-04)."""

    __tablename__ = "enrollments"
    __table_args__ = {"schema": "learning"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.courses.id"))
    type: Mapped[EnrollmentType] = mapped_column(
        pg_enum(EnrollmentType, "enrollment_type", "learning")
    )
    assignment_id: Mapped[uuid.UUID | None]  # FK comes with learning.course_assignments
    status: Mapped[EnrollmentStatus] = mapped_column(
        pg_enum(EnrollmentStatus, "enrollment_status", "learning"),
        server_default=EnrollmentStatus.ACTIVE.value,
    )
    due_date: Mapped[date | None] = mapped_column(Date)
    progress_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), server_default="0")
    last_lesson_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.lessons.id"))
    enrolled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    enrolled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_accessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    removed_reason: Mapped[str | None] = mapped_column(String(500))


class LessonProgress(Base):
    __tablename__ = "lesson_progress"
    __table_args__ = {"schema": "learning"}

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"), primary_key=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.lessons.id"), primary_key=True)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learning.enrollments.id"))
    status: Mapped[ProgressStatus] = mapped_column(
        pg_enum(ProgressStatus, "progress_status", "learning"),
        server_default=ProgressStatus.NOT_STARTED.value,
    )
    # Video: where to resume, in ms. Text: index of the block being read. Slides: slide number.
    position_ms: Mapped[int | None] = mapped_column(Integer)
    # Video: the parts really played, in ms; skipping ahead adds nothing (UC-05 step 8).
    watched_ranges: Mapped[list[Range[int]] | None] = mapped_column(INT4MULTIRANGE)
    watched_ms: Mapped[int] = mapped_column(Integer, server_default="0")
    max_position_ms: Mapped[int] = mapped_column(Integer, server_default="0")
    quiz_grade: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
