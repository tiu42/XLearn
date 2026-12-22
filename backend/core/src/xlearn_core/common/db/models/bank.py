"""SQLAlchemy models for schema bank (7.4): what quizzes read so far."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from xlearn_core.common.db.models.core import pg_enum
from xlearn_shared.db_base import Base


class QuestionStatus(enum.StrEnum):
    DRAFT = "DRAFT"  # never reaches learners (UC-19 step 5)
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    RETIRED = "RETIRED"


class QuestionSource(enum.StrEnum):
    MANUAL = "MANUAL"
    AI = "AI"
    IMPORT = "IMPORT"


class QuestionUsage(enum.StrEnum):
    PRACTICE = "PRACTICE"  # in-video questions and quizzes
    EXAM = "EXAM"
    BOTH = "BOTH"


class QuestionType(enum.StrEnum):
    SINGLE = "SINGLE"
    MULTI = "MULTI"
    TRUE_FALSE = "TRUE_FALSE"
    FILL = "FILL"
    SHORT_TEXT = "SHORT_TEXT"  # exams only: quizzes are graded automatically (18/12/2026)


class QuestionDifficulty(enum.StrEnum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = {"schema": "bank"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    # The bank it is in: a course's, or that of an exam without a course (one of the two).
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content.courses.id"))
    exam_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("exam.exams.id"))
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("bank.question_versions.id", use_alter=True)
    )
    type: Mapped[QuestionType] = mapped_column(pg_enum(QuestionType, "question_type", "bank"))
    usage: Mapped[QuestionUsage] = mapped_column(
        pg_enum(QuestionUsage, "question_usage", "bank"),
        server_default=QuestionUsage.PRACTICE.value,
    )
    status: Mapped[QuestionStatus] = mapped_column(
        pg_enum(QuestionStatus, "question_status", "bank"),
        server_default=QuestionStatus.DRAFT.value,
    )
    source: Mapped[QuestionSource] = mapped_column(
        pg_enum(QuestionSource, "question_source", "bank")
    )
    difficulty: Mapped[QuestionDifficulty] = mapped_column(
        pg_enum(QuestionDifficulty, "question_difficulty", "bank"),
        server_default=QuestionDifficulty.MEDIUM.value,
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class QuestionVersion(Base):
    """Never changes. ``options``: [{id, text, is_correct}] for SINGLE / MULTI / TRUE_FALSE;
    ``accepted_answers``: [str] for FILL, matched without accents or case."""

    __tablename__ = "question_versions"
    __table_args__ = {"schema": "bank"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank.questions.id"))
    version_no: Mapped[int] = mapped_column(Integer)
    stem: Mapped[str] = mapped_column(Text)
    stem_rich: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    options: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    accepted_answers: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True))
    explanation: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QuestionTopic(Base):
    __tablename__ = "question_topics"
    __table_args__ = {"schema": "bank"}

    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bank.questions.id"), primary_key=True
    )
    topic_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content.topics.id"), primary_key=True)
