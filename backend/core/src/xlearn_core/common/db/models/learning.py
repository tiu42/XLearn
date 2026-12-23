"""SQLAlchemy models for schema learning (7.5): the tables built so far."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import INT4MULTIRANGE, JSONB, Range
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


class AssignmentTarget(enum.StrEnum):
    USER = "USER"
    DEPARTMENT = "DEPARTMENT"
    GROUP = "GROUP"  # a user group (UC-22)


class ProgressStatus(enum.StrEnum):
    NOT_STARTED = "NOT_STARTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"


class AttemptSource(enum.StrEnum):
    IN_VIDEO = "IN_VIDEO"
    QUIZ = "QUIZ"


class AttemptOutcome(enum.StrEnum):
    ANSWERED = "ANSWERED"
    SKIPPED = "SKIPPED"  # in-video questions only


class CertificateStatus(enum.StrEnum):
    VALID = "VALID"
    REVOKED = "REVOKED"  # expiry is not stored: it follows expires_at (21/12/2026)


class QuizAttemptStatus(enum.StrEnum):
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"  # graded at once: quizzes have no manual grading (18/12/2026)


class CourseAssignment(Base):
    """What an instructor decided: a person or a department, and by when. While active, a
    department's also counts for people who join it later (UC-15 7a, applied by UC-22)."""

    __tablename__ = "course_assignments"
    __table_args__ = {"schema": "learning"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.courses.id"))
    target: Mapped[AssignmentTarget] = mapped_column(
        pg_enum(AssignmentTarget, "assignment_target", "learning")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.departments.id"))
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.user_groups.id"))
    include_sub_departments: Mapped[bool] = mapped_column(Boolean, server_default="true")
    due_date: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    assigned_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deactivated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))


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
    # The last assignment that made the enrollment ASSIGNED.
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("learning.course_assignments.id")
    )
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


class QuizAttempt(Base):
    """UC-08. Its questions are fixed in quiz_attempt_questions when it starts."""

    __tablename__ = "quiz_attempts"
    __table_args__ = {"schema": "learning"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.lessons.id"))
    enrollment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learning.enrollments.id"))
    attempt_no: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[QuizAttemptStatus] = mapped_column(
        pg_enum(QuizAttemptStatus, "quiz_attempt_status", "learning"),
        server_default=QuizAttemptStatus.IN_PROGRESS.value,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Server time: min(started_at + time limit, closes_at); None when neither is set.
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    auto_submitted: Mapped[bool] = mapped_column(Boolean, server_default="false")
    score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    max_score: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    passed: Mapped[bool | None] = mapped_column(Boolean)
    # Slots left empty: a topic without enough APPROVED questions, a retired fixed one (2a).
    missing_slots: Mapped[int] = mapped_column(SmallInteger, server_default="0")


class QuizAttemptQuestion(Base):
    __tablename__ = "quiz_attempt_questions"
    __table_args__ = {"schema": "learning"}

    attempt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning.quiz_attempts.id"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)  # from 1, as shown
    slot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.quiz_slots.id"))
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank.questions.id"))
    question_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank.question_versions.id"))
    points: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    # Option ids in the order shown; the learner's keys A, B, … index into it.
    option_order: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True))
    # {selectedKeys: [..]} or {textAnswer: ".."}, as the client sent it.
    response: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    flagged: Mapped[bool] = mapped_column(Boolean, server_default="false")
    saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_correct: Mapped[bool | None] = mapped_column(Boolean)
    score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))


class QuestionAttempt(Base):
    """One answer to an in-video question, or to a question of a submitted quiz attempt
    (UC-05, UC-08; D-19). Exams never write here. Rows are never updated."""

    __tablename__ = "question_attempts"
    __table_args__ = {"schema": "learning"}

    # In-video: made by the client, so that sending again is harmless (UC-05 3b).
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank.questions.id"))
    question_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank.question_versions.id"))
    source: Mapped[AttemptSource] = mapped_column(
        pg_enum(AttemptSource, "attempt_source", "learning")
    )
    outcome: Mapped[AttemptOutcome] = mapped_column(
        pg_enum(AttemptOutcome, "attempt_outcome", "learning")
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.lessons.id"))
    checkpoint_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content.video_checkpoints.id")
    )
    quiz_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("learning.quiz_attempts.id")
    )
    # {selectedKeys, optionIds} or {textAnswer}; None when skipped or left empty.
    response: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    is_correct: Mapped[bool | None] = mapped_column(Boolean)  # None when skipped
    response_time_ms: Mapped[int | None] = mapped_column(Integer)


class Certificate(Base):
    """Issued by the system for a completed course or a passed exam (UC-13). ``title`` and
    ``holder_name`` keep the course's or exam's title and the learner's name at issue time."""

    __tablename__ = "certificates"
    __table_args__ = {"schema": "learning"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.courses.id"))
    # FKs to schema exam in the database; not declared, so learning models load without exam.
    exam_id: Mapped[uuid.UUID | None]
    exam_attempt_id: Mapped[uuid.UUID | None]
    title: Mapped[str] = mapped_column(String(250))
    holder_name: Mapped[str] = mapped_column(String(200))  # full name at issue time (UC-14)
    verification_code: Mapped[str] = mapped_column(String(16))
    status: Mapped[CertificateStatus] = mapped_column(
        pg_enum(CertificateStatus, "certificate_status", "learning"),
        server_default=CertificateStatus.VALID.value,
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # None: never
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    revoked_reason: Mapped[str | None] = mapped_column(String(500))
    # The company-wide layout active at issue time; None before any existed (UC-22 step 6).
    settings_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("learning.certificate_settings.id")
    )


class CertificateSettings(Base):
    """The company-wide certificate layout (UC-22 step 6); each save adds a row, one active."""

    __tablename__ = "certificate_settings"
    __table_args__ = {"schema": "learning"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    company_name: Mapped[str | None] = mapped_column(String(200))
    signer_name: Mapped[str | None] = mapped_column(String(200))
    signer_title: Mapped[str | None] = mapped_column(String(200))
    logo_image_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.media_assets.id"))
    signature_image_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content.media_assets.id")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
