"""Data access for the Quizzes module (content.quizzes, quiz_slots, bank.*, learning.quiz_*)."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.bank import (
    Question,
    QuestionStatus,
    QuestionTopic,
    QuestionType,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import Quiz, QuizSlot
from xlearn_core.common.db.models.learning import (
    QuizAttempt,
    QuizAttemptQuestion,
    QuizAttemptStatus,
)


@dataclass(frozen=True)
class Drawn:
    """A question an attempt may be given: APPROVED, for practice, its current version."""

    question_id: uuid.UUID
    type: QuestionType
    version: QuestionVersion


async def find_quiz(db: AsyncSession, lesson_id: uuid.UUID) -> Quiz | None:
    return await db.get(Quiz, lesson_id)


async def list_slots(db: AsyncSession, lesson_id: uuid.UUID) -> list[QuizSlot]:
    rows = await db.scalars(
        select(QuizSlot).where(QuizSlot.lesson_id == lesson_id).order_by(QuizSlot.position)
    )
    return list(rows)


async def slot_totals(db: AsyncSession, lesson_id: uuid.UUID) -> tuple[int, Decimal]:
    """(question count, total points) of the quiz as set up."""
    row = (
        await db.execute(
            select(func.count(), func.coalesce(func.sum(QuizSlot.points), 0)).where(
                QuizSlot.lesson_id == lesson_id
            )
        )
    ).one()
    return row[0], Decimal(row[1])


def _eligible(course_id: uuid.UUID) -> Select[uuid.UUID, QuestionType, QuestionVersion]:
    return (
        select(Question.id, Question.type, QuestionVersion)
        .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
        .where(
            Question.course_id == course_id,
            Question.status == QuestionStatus.APPROVED,
            Question.usage.in_((QuestionUsage.PRACTICE, QuestionUsage.BOTH)),
        )
    )


async def eligible_questions(
    db: AsyncSession, course_id: uuid.UUID, question_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, Drawn]:
    if not question_ids:
        return {}
    rows = await db.execute(_eligible(course_id).where(Question.id.in_(question_ids)))
    return {qid: Drawn(qid, qtype, version) for qid, qtype, version in rows}


async def draw_from_topic(
    db: AsyncSession,
    course_id: uuid.UUID,
    topic_id: uuid.UUID,
    count: int,
    exclude: Collection[uuid.UUID],
) -> list[Drawn]:
    """Up to ``count`` questions of the topic at random, none of ``exclude`` (UC-08 step 2)."""
    query = (
        _eligible(course_id)
        .join(QuestionTopic, QuestionTopic.question_id == Question.id)
        .where(QuestionTopic.topic_id == topic_id)
        .order_by(func.random())
        .limit(count)
    )
    if exclude:
        query = query.where(Question.id.not_in(exclude))
    return [Drawn(qid, qtype, version) for qid, qtype, version in await db.execute(query)]


async def list_attempts(
    db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID
) -> list[QuizAttempt]:
    """Oldest first. Read fresh: the caller may have changed them in this transaction."""
    rows = await db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.user_id == user_id, QuizAttempt.lesson_id == lesson_id)
        .order_by(QuizAttempt.attempt_no)
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def find_attempt_lesson(
    db: AsyncSession, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> uuid.UUID | None:
    """The quiz of the caller's attempt; None for an attempt of someone else."""
    return await db.scalar(
        select(QuizAttempt.lesson_id).where(
            QuizAttempt.id == attempt_id, QuizAttempt.user_id == user_id
        )
    )


async def find_attempt(db: AsyncSession, attempt_id: uuid.UUID) -> QuizAttempt | None:
    return await db.scalar(
        select(QuizAttempt)
        .where(QuizAttempt.id == attempt_id)
        .execution_options(populate_existing=True)
    )


async def list_attempt_questions(
    db: AsyncSession, attempt_id: uuid.UUID
) -> list[tuple[QuizAttemptQuestion, QuestionVersion, QuestionType]]:
    rows = await db.execute(
        select(QuizAttemptQuestion, QuestionVersion, Question.type)
        .join(QuestionVersion, QuestionVersion.id == QuizAttemptQuestion.question_version_id)
        .join(Question, Question.id == QuizAttemptQuestion.question_id)
        .where(QuizAttemptQuestion.attempt_id == attempt_id)
        .order_by(QuizAttemptQuestion.position)
    )
    return [(aq, version, qtype) for aq, version, qtype in rows]


async def find_attempt_question(
    db: AsyncSession, attempt_id: uuid.UUID, position: int
) -> tuple[QuizAttemptQuestion, QuestionType] | None:
    row = (
        await db.execute(
            select(QuizAttemptQuestion, Question.type)
            .join(Question, Question.id == QuizAttemptQuestion.question_id)
            .where(
                QuizAttemptQuestion.attempt_id == attempt_id,
                QuizAttemptQuestion.position == position,
            )
        )
    ).one_or_none()
    return (row[0], row[1]) if row else None


async def last_saved_at(db: AsyncSession, attempt_id: uuid.UUID) -> datetime | None:
    return await db.scalar(
        select(func.max(QuizAttemptQuestion.saved_at)).where(
            QuizAttemptQuestion.attempt_id == attempt_id
        )
    )


def in_progress(attempts: Collection[QuizAttempt]) -> QuizAttempt | None:
    return next((a for a in attempts if a.status == QuizAttemptStatus.IN_PROGRESS), None)
