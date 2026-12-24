"""Data access for the Questions module (bank.*, content.topics)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from sqlalchemy import ColumnElement, exists, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.bank import (
    Question,
    QuestionDifficulty,
    QuestionSource,
    QuestionStatus,
    QuestionTopic,
    QuestionType,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import Lesson, QuizSlot, Topic
from xlearn_core.common.db.models.core import User
from xlearn_core.common.db.models.exam import ExamAnswer, ExamAttemptQuestion, ExamRule
from xlearn_core.common.db.models.learning import AttemptOutcome, QuestionAttempt
from xlearn_core.common.pagination import Cursor, after
from xlearn_core.common.question_banks import Bank
from xlearn_core.common.video_checkpoints import ASKED_TYPES


class QuestionPlace(StrEnum):
    """Where questions are being chosen for."""

    QUIZ = "QUIZ"
    VIDEO = "VIDEO"
    EXAM = "EXAM"


@dataclass(frozen=True)
class QuestionFilter:
    q: str | None = None
    topic_id: uuid.UUID | None = None
    type: QuestionType | None = None
    difficulty: QuestionDifficulty | None = None
    status: QuestionStatus | None = None
    source: QuestionSource | None = None
    usage: QuestionUsage | None = None
    usable_in: QuestionPlace | None = None
    exclude: Collection[uuid.UUID] = ()


def _usable_in(place: QuestionPlace) -> list[ColumnElement[bool]]:
    """By usage and type; whether it is approved is the status filter's."""
    if place == QuestionPlace.EXAM:
        return [Question.usage != QuestionUsage.PRACTICE]
    return [
        Question.usage != QuestionUsage.EXAM,
        Question.type.in_(ASKED_TYPES)
        if place == QuestionPlace.VIDEO
        else Question.type != QuestionType.SHORT_TEXT,
    ]


@dataclass
class Stats:
    answers: int = 0
    right: int = 0

    @property
    def correct_pct(self) -> float | None:
        return round(100 * self.right / self.answers, 1) if self.answers else None


@dataclass(frozen=True)
class FoundQuestions:
    rows: list[tuple[Question, QuestionVersion]] = field(default_factory=list)
    counts: dict[QuestionStatus, int] = field(default_factory=dict)


async def list_questions(
    db: AsyncSession,
    bank: Bank,
    flt: QuestionFilter,
    *,
    cursor: Cursor | None,
    limit: int,
) -> FoundQuestions:
    """Newest first, and how many there are per status whatever the status filter."""
    conditions: list[ColumnElement[bool]] = [bank.has_question()]
    if flt.type:
        conditions.append(Question.type == flt.type)
    if flt.difficulty:
        conditions.append(Question.difficulty == flt.difficulty)
    if flt.source:
        conditions.append(Question.source == flt.source)
    if flt.usage:
        conditions.append(Question.usage == flt.usage)
    if flt.usable_in:
        conditions.extend(_usable_in(flt.usable_in))
    if flt.exclude:
        conditions.append(Question.id.not_in(flt.exclude))
    if flt.topic_id:
        conditions.append(
            Question.id.in_(
                select(QuestionTopic.question_id).where(QuestionTopic.topic_id == flt.topic_id)
            )
        )
    if flt.q:
        conditions.append(plain_search(flt.q, QuestionVersion.stem))
    grouped = await db.execute(
        select(Question.status, func.count())
        .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
        .where(*conditions)
        .group_by(Question.status)
    )
    query = (
        select(Question, QuestionVersion)
        .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
        .where(*conditions)
        .order_by(Question.created_at.desc(), Question.id.desc())
        .limit(limit)
    )
    if flt.status:
        query = query.where(Question.status == flt.status)
    if cursor:
        table = Question.__table__.c
        query = query.where(after(cursor, literal(0), table.created_at, table.id))
    return FoundQuestions(
        rows=[(question, version) for question, version in await db.execute(query)],
        counts={status: count for status, count in grouped},
    )


async def topics_of(
    db: AsyncSession, question_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[Topic]]:
    topics: dict[uuid.UUID, list[Topic]] = defaultdict(list)
    for question_id, topic in await db.execute(
        select(QuestionTopic.question_id, Topic)
        .join(Topic, Topic.id == QuestionTopic.topic_id)
        .where(QuestionTopic.question_id.in_(question_ids))
        .order_by(Topic.position, Topic.name, Topic.id)
    ):
        topics[question_id].append(topic)
    return topics


async def stats_of(db: AsyncSession, question_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, Stats]:
    """Answers given in videos and quizzes, and the graded ones in exams; blanks do not count."""
    stats: dict[uuid.UUID, Stats] = defaultdict(Stats)
    practice = (
        select(
            QuestionAttempt.question_id,
            func.count(),
            func.count().filter(QuestionAttempt.is_correct.is_(True)),
        )
        .where(
            QuestionAttempt.question_id.in_(question_ids),
            QuestionAttempt.outcome == AttemptOutcome.ANSWERED,
            QuestionAttempt.response.is_not(None),
        )
        .group_by(QuestionAttempt.question_id)
    )
    exams = (
        select(
            ExamAttemptQuestion.question_id,
            func.count(),
            func.count().filter(ExamAnswer.is_correct.is_(True)),
        )
        .join(
            ExamAnswer,
            (ExamAnswer.attempt_id == ExamAttemptQuestion.attempt_id)
            & (ExamAnswer.position == ExamAttemptQuestion.position),
        )
        .where(
            ExamAttemptQuestion.question_id.in_(question_ids),
            ExamAnswer.response.is_not(None),
            ExamAnswer.is_correct.is_not(None),
        )
        .group_by(ExamAttemptQuestion.question_id)
    )
    for query in (practice, exams):
        for question_id, answers, right in await db.execute(query):
            stats[question_id].answers += answers
            stats[question_id].right += right
    return stats


async def current_version(db: AsyncSession, question: Question) -> QuestionVersion:
    assert question.current_version_id is not None
    return await db.get_one(QuestionVersion, question.current_version_id)


async def last_version_no(db: AsyncSession, question_id: uuid.UUID) -> int:
    query = select(func.max(QuestionVersion.version_no)).where(
        QuestionVersion.question_id == question_id
    )
    return await db.scalar(query) or 0


async def list_versions(
    db: AsyncSession, question_id: uuid.UUID
) -> list[tuple[QuestionVersion, str | None]]:
    """Newest first, each with who wrote it."""
    rows = await db.execute(
        select(QuestionVersion, User.full_name)
        .outerjoin(User, User.id == QuestionVersion.created_by)
        .where(QuestionVersion.question_id == question_id)
        .order_by(QuestionVersion.version_no.desc())
    )
    return [(version, name) for version, name in rows]


# ---------- Topics


async def list_topics(db: AsyncSession, bank: Bank) -> list[Topic]:
    return list(
        await db.scalars(
            select(Topic).where(bank.has_topic()).order_by(Topic.position, Topic.name, Topic.id)
        )
    )


async def count_by_topic(db: AsyncSession, bank: Bank) -> dict[uuid.UUID, tuple[int, int]]:
    """(questions, approved ones) of each topic that has any."""
    rows = await db.execute(
        select(
            QuestionTopic.topic_id,
            func.count(),
            func.count().filter(Question.status == QuestionStatus.APPROVED),
        )
        .join(Question, Question.id == QuestionTopic.question_id)
        .where(bank.has_question())
        .group_by(QuestionTopic.topic_id)
    )
    return {topic_id: (total, approved) for topic_id, total, approved in rows}


async def topic_in_use(db: AsyncSession, topic: Topic) -> bool:
    """By a question, a quiz or an exam."""
    places: list[ColumnElement[Any]] = [
        exists().where(QuestionTopic.topic_id == topic.id),
        exists().where(QuizSlot.topic_id == topic.id),
        exists().where(
            Lesson.course_id == topic.course_id,
            Lesson.draft_quiz.contains({"slots": [{"topic_id": str(topic.id)}]}),
        ),
        exists().where(ExamRule.topic_id == topic.id),
    ]
    return bool(await db.scalar(select(or_(*places))))
