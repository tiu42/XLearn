"""SQLAlchemy models for schema exam (7.7): exams, their candidates, attempts and answers.

Nothing here refers to schema ai, and the AI service's database role cannot read this schema
(NFR-AI-08).
"""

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
    ForeignKeyConstraint,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from xlearn_core.common.db.models.bank import QuestionDifficulty
from xlearn_core.common.db.models.core import pg_enum
from xlearn_shared.db_base import Base


class ExamStatus(enum.StrEnum):
    """No CLOSED (20/12/2026): open_at and close_at alone tell whether it is over."""

    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class ExamGradingMethod(enum.StrEnum):
    HIGHEST = "HIGHEST"
    LAST = "LAST"


class ReviewMode(enum.StrEnum):
    IMMEDIATE = "IMMEDIATE"
    AFTER_CLOSE = "AFTER_CLOSE"
    NEVER = "NEVER"


class ExamAttemptStatus(enum.StrEnum):
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"
    PENDING_GRADING = "PENDING_GRADING"  # a SHORT_TEXT answer waits for the instructor
    GRADED = "GRADED"


class SebConfigSource(enum.StrEnum):
    GENERATED = "GENERATED"
    UPLOADED = "UPLOADED"


class Exam(Base):
    __tablename__ = "exams"
    __table_args__ = {"schema": "exam"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.courses.id"))
    title: Mapped[str] = mapped_column(String(250))
    description: Mapped[str | None] = mapped_column(Text)
    # None: the cover of its course, if any (24/12/2026).
    cover_image_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.media_assets.id"))
    status: Mapped[ExamStatus] = mapped_column(
        pg_enum(ExamStatus, "exam_status", "exam"), server_default=ExamStatus.DRAFT.value
    )
    # None: not scheduled, opened by hand. Opening or closing by hand writes now() here.
    open_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # None: open until closed by hand.
    close_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int] = mapped_column(SmallInteger)
    max_attempts: Mapped[int] = mapped_column(SmallInteger, server_default="1")
    grading_method: Mapped[ExamGradingMethod] = mapped_column(
        pg_enum(ExamGradingMethod, "exam_grading_method", "exam"),
        server_default=ExamGradingMethod.HIGHEST.value,
    )
    pass_score_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    shuffle_questions: Mapped[bool] = mapped_column(Boolean, server_default="true")
    shuffle_options: Mapped[bool] = mapped_column(Boolean, server_default="true")
    # NEVER by default: only the score, unless the instructor allows the review (UC-12 3a).
    review_mode: Mapped[ReviewMode] = mapped_column(
        pg_enum(ReviewMode, "review_mode", "exam"), server_default=ReviewMode.NEVER.value
    )
    # What the review holds once allowed, as on quizzes.
    review_show_correctness: Mapped[bool] = mapped_column(Boolean, server_default="true")
    review_show_answer: Mapped[bool] = mapped_column(Boolean, server_default="true")
    review_show_explanation: Mapped[bool] = mapped_column(Boolean, server_default="true")
    results_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Results show as soon as an attempt is graded: publishing the exam publishes them too.
    publish_on_submit: Mapped[bool] = mapped_column(Boolean, server_default="false")
    require_seb: Mapped[bool] = mapped_column(Boolean, server_default="false")
    seb_config_key: Mapped[str | None] = mapped_column(String(64))
    seb_browser_exam_keys: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    seb_quit_url: Mapped[str | None] = mapped_column(String(500))
    # The .seb file whose key is seb_config_key; only read to be downloaded.
    seb_config: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    seb_config_source: Mapped[str | None] = mapped_column(String(10))  # SebConfigSource
    seb_config_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    issues_certificate: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # None: the certificate never expires (as on courses).
    certificate_validity_months: Mapped[int | None] = mapped_column(SmallInteger)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExamQuestion(Base):
    """A fixed question (UC-20 step 3)."""

    __tablename__ = "exam_questions"
    __table_args__ = {"schema": "exam"}

    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exam.exams.id"), primary_key=True)
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bank.questions.id"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger)
    points: Mapped[Decimal] = mapped_column(Numeric(6, 2), server_default="1")


class ExamRule(Base):
    """``question_count`` random questions of a topic, fixed, not adaptive (UC-20 step 3)."""

    __tablename__ = "exam_rules"
    __table_args__ = {"schema": "exam"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exam.exams.id"))
    topic_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.topics.id"))
    difficulty: Mapped[QuestionDifficulty | None] = mapped_column(
        pg_enum(QuestionDifficulty, "question_difficulty", "bank")
    )
    question_count: Mapped[int] = mapped_column(SmallInteger)
    points_each: Mapped[Decimal] = mapped_column(Numeric(6, 2), server_default="1")


class ExamAssignee(Base):
    """Exactly one of user, department (and the ones below it), course (its active and
    completed enrollments) or user group (UC-22)."""

    __tablename__ = "exam_assignees"
    __table_args__ = {"schema": "exam"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exam.exams.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.departments.id"))
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.courses.id"))
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.user_groups.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExamInstructor(Base):
    """Who writes the paper of an exam without a course and grades it, with one owner (a
    training manager). An exam of a course follows the course's instructors (22/12/2026)."""

    __tablename__ = "exam_instructors"
    __table_args__ = {"schema": "exam"}

    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exam.exams.id"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"), primary_key=True)
    is_owner: Mapped[bool] = mapped_column(Boolean, server_default="false")
    assigned_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ExamOverride(Base):
    """Extra attempts or minutes for one candidate (UC-20 6a)."""

    __tablename__ = "exam_overrides"
    __table_args__ = {"schema": "exam"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exam.exams.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    extra_attempts: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    extra_minutes: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    reason: Mapped[str] = mapped_column(String(300))
    granted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExamAttempt(Base):
    """UC-11."""

    __tablename__ = "exam_attempts"
    __table_args__ = {"schema": "exam"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    exam_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exam.exams.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    attempt_no: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[ExamAttemptStatus] = mapped_column(
        pg_enum(ExamAttemptStatus, "exam_attempt_status", "exam"),
        server_default=ExamAttemptStatus.IN_PROGRESS.value,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Server time: started_at + duration + extra minutes, never past close_at.
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    auto_submitted: Mapped[bool] = mapped_column(Boolean, server_default="false")
    score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    max_score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    passed: Mapped[bool | None] = mapped_column(Boolean)
    seb_verified: Mapped[bool] = mapped_column(Boolean, server_default="false")
    client_ip: Mapped[str | None] = mapped_column(INET)


class ExamAttemptQuestion(Base):
    """A question of an attempt's paper, fixed when the attempt starts (UC-11 step 3)."""

    __tablename__ = "exam_attempt_questions"
    __table_args__ = {"schema": "exam"}

    attempt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exam.exam_attempts.id"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)  # from 1, as shown
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank.questions.id"))
    question_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank.question_versions.id"))
    points: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    # Option ids in the order shown; the candidate's keys A, B, … index into it.
    option_order: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True))


class ExamAnswer(Base):
    """The candidate's answer to one question (UC-11 step 4), graded on submit (step 6)."""

    __tablename__ = "exam_answers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["attempt_id", "position"],
            ["exam.exam_attempt_questions.attempt_id", "exam.exam_attempt_questions.position"],
        ),
        {"schema": "exam"},
    )

    attempt_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    # {selectedKeys: [..]} or {textAnswer: ".."}; null: not answered.
    response: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    flagged: Mapped[bool] = mapped_column(Boolean, server_default="false")
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Null for a SHORT_TEXT answer waiting for the instructor (UC-11 6a).
    is_correct: Mapped[bool | None] = mapped_column(Boolean)
    auto_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    manual_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    graded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    grade_reason: Mapped[str | None] = mapped_column(String(500))
