"""A quiz as its instructor edits it (UC-16 step 3). Shared by the Lessons and Quizzes modules
(editing, preview, taking) and the Courses module (outline, duplicating, publishing).

``lessons.draft_quiz`` holds the settings and the questions as edited, waiting for the next
publishing; null when there is nothing newer than content.quizzes and quiz_slots, which are what
learners have (Q1 of 22/12/2026). Once someone has started an attempt the questions are locked
(UC-16 3b): whatever the draft had of them is dropped, only its settings still count.
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Collection
from decimal import Decimal
from typing import Annotated, Any, Self

from pydantic import AwareDatetime, ConfigDict, Field, PlainSerializer, model_validator
from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.bank import (
    Question,
    QuestionStatus,
    QuestionTopic,
    QuestionType,
    QuestionUsage,
)
from xlearn_core.common.db.models.content import (
    Lesson,
    Quiz,
    QuizGradingMethod,
    QuizReviewPolicy,
    QuizSlot,
    QuizSlotKind,
)
from xlearn_core.common.db.models.learning import QuizAttempt
from xlearn_core.common.schemas import ApiModel

MAX_SLOTS = 200
# Graded by the system at once; SHORT_TEXT is for exams.
QUIZ_TYPES = frozenset(
    {QuestionType.SINGLE, QuestionType.MULTI, QuestionType.TRUE_FALSE, QuestionType.FILL}
)

_AsNumber = PlainSerializer(float, return_type=float, when_used="json")
Points = Annotated[Decimal, Field(gt=0, le=1000, decimal_places=2), _AsNumber]
Score = Annotated[Decimal, Field(ge=0, le=99_999, decimal_places=2), _AsNumber]


class QuizSettings(ApiModel):
    model_config = ConfigDict(extra="forbid")

    opens_at: AwareDatetime | None
    closes_at: AwareDatetime | None
    time_limit_minutes: int | None = Field(ge=1, le=1440)
    max_attempts: int | None = Field(ge=1, le=100)
    grading_method: QuizGradingMethod
    pass_score: Score
    shuffle_questions: bool
    shuffle_options: bool
    review_policy: QuizReviewPolicy
    review_show_correctness: bool
    review_show_answer: bool
    review_show_explanation: bool

    @model_validator(mode="after")
    def _closes_after_opening(self) -> Self:
        if self.opens_at and self.closes_at and self.closes_at <= self.opens_at:
            raise ValueError("closesAt must come after opensAt")
        return self


class DraftSlot(ApiModel):
    """A fixed question, or one drawn from a topic for each attempt."""

    model_config = ConfigDict(extra="forbid")

    question_id: uuid.UUID | None
    topic_id: uuid.UUID | None
    points: Points

    @model_validator(mode="after")
    def _one_or_the_other(self) -> Self:
        if (self.question_id is None) == (self.topic_id is None):
            raise ValueError("a slot has either a question or a topic")
        return self

    @property
    def kind(self) -> QuizSlotKind:
        return QuizSlotKind.QUESTION if self.question_id else QuizSlotKind.RANDOM


class QuizDraft(ApiModel):
    model_config = ConfigDict(extra="forbid")

    settings: QuizSettings
    slots: list[DraftSlot] = Field(max_length=MAX_SLOTS)

    @property
    def total_points(self) -> Decimal:
        return sum((slot.points for slot in self.slots), Decimal(0))


def load(lesson: Lesson) -> QuizDraft | None:
    return None if lesson.draft_quiz is None else QuizDraft.model_validate(lesson.draft_quiz)


def dump(draft: QuizDraft) -> dict[str, Any]:
    return draft.model_dump(mode="json")


def settings_of(quiz: Quiz) -> QuizSettings:
    """As they are, which may break rules newer than the quiz: not validated."""
    return QuizSettings.model_construct(
        **{name: getattr(quiz, name) for name in QuizSettings.model_fields}
    )


async def published(db: AsyncSession, lesson_id: uuid.UUID) -> QuizDraft | None:
    """What learners have; None for a lesson that is no quiz."""
    quiz = await db.get(Quiz, lesson_id)
    if quiz is None:
        return None
    rows = await db.scalars(
        select(QuizSlot).where(QuizSlot.lesson_id == lesson_id).order_by(QuizSlot.position)
    )
    return QuizDraft.model_construct(
        settings=settings_of(quiz),
        slots=[
            DraftSlot.model_construct(
                question_id=slot.question_id, topic_id=slot.topic_id, points=slot.points
            )
            for slot in rows
        ],
    )


async def attempted(db: AsyncSession, lesson_ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    """The quizzes someone has started an attempt of."""
    rows = await db.scalars(
        select(QuizAttempt.lesson_id).where(QuizAttempt.lesson_id.in_(lesson_ids)).distinct()
    )
    return set(rows)


async def current(db: AsyncSession, lesson: Lesson) -> QuizDraft | None:
    """The newest settings and questions."""
    live = await published(db, lesson.id)
    draft = load(lesson)
    if live is None or draft is None:
        return live
    if await attempted(db, [lesson.id]):
        return draft.model_copy(update={"slots": live.slots})
    return draft


def askable(course_id: uuid.UUID) -> ColumnElement[bool]:
    """Questions a quiz of the course may ask."""
    return and_(
        Question.course_id == course_id,
        Question.status == QuestionStatus.APPROVED,
        Question.usage.in_((QuestionUsage.PRACTICE, QuestionUsage.BOTH)),
        Question.type.in_(QUIZ_TYPES),
        Question.current_version_id.is_not(None),
    )


async def topic_supply(
    db: AsyncSession, course_id: uuid.UUID, slots: list[DraftSlot]
) -> dict[uuid.UUID, tuple[int, int]]:
    """For each topic questions are drawn from: (how many are needed, how many there are). The
    fixed questions of the quiz are never drawn."""
    needed = Counter(slot.topic_id for slot in slots if slot.topic_id)
    if not needed:
        return {}
    fixed = [slot.question_id for slot in slots if slot.question_id]
    rows = await db.execute(
        select(QuestionTopic.topic_id, func.count())
        .join(Question, Question.id == QuestionTopic.question_id)
        .where(
            QuestionTopic.topic_id.in_(needed),
            askable(course_id),
            Question.id.not_in(fixed),
        )
        .group_by(QuestionTopic.topic_id)
    )
    available = {topic_id: count for topic_id, count in rows}
    return {topic_id: (count, available.get(topic_id, 0)) for topic_id, count in needed.items()}
