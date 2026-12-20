"""The in-video questions learners see (UC-05 steps 2 and 4, 2b). Shared by the Lessons module
(markers on the progress bar), the Courses module (count in the outline) and the Quizzes module
(the question and the answer)."""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.bank import (
    Question,
    QuestionStatus,
    QuestionType,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import CheckpointStatus, Lesson, VideoCheckpoint
from xlearn_core.common.db.models.learning import (
    AttemptOutcome,
    AttemptSource,
    QuestionAttempt,
)
from xlearn_core.common.schemas import ApiModel

# Types a checkpoint may ask (UC-05 step 4); others are hidden, should one get there.
ASKED_TYPES = (QuestionType.SINGLE, QuestionType.MULTI, QuestionType.TRUE_FALSE)


class CheckpointState(StrEnum):
    PENDING = "PENDING"
    ANSWERED = "ANSWERED"
    SKIPPED = "SKIPPED"


class CheckpointMarker(ApiModel):
    """A checkpoint on the progress bar: where it is, never what it asks (8.5)."""

    id: uuid.UUID
    at_ms: int
    state: CheckpointState
    allow_skip: bool


def _only_visible[Q: Select[*tuple[Any, ...]]](query: Q) -> Q:
    """ACTIVE checkpoints whose question is APPROVED, for practice, of an asked type and of the
    lesson's course. A retired question hides its checkpoint (2b)."""
    return (
        query.join(Lesson, Lesson.id == VideoCheckpoint.lesson_id)
        .join(Question, Question.id == VideoCheckpoint.question_id)
        .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
        .where(
            VideoCheckpoint.status == CheckpointStatus.ACTIVE,
            Question.course_id == Lesson.course_id,
            Question.status == QuestionStatus.APPROVED,
            Question.usage.in_((QuestionUsage.PRACTICE, QuestionUsage.BOTH)),
            Question.type.in_(ASKED_TYPES),
        )
    )


def visible() -> Select[VideoCheckpoint, QuestionType, QuestionVersion]:
    """The checkpoints learners see, with the type and current version of their question."""
    return _only_visible(select(VideoCheckpoint, Question.type, QuestionVersion))


def state_of(attempt: QuestionAttempt | None) -> CheckpointState:
    if attempt is None:
        return CheckpointState.PENDING
    if attempt.outcome == AttemptOutcome.SKIPPED:
        return CheckpointState.SKIPPED
    return CheckpointState.ANSWERED


async def markers(
    db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID
) -> list[CheckpointMarker]:
    """The lesson's checkpoints in time order, each with what the learner did there."""
    rows = await db.execute(
        visible()
        .add_columns(QuestionAttempt)
        .outerjoin(
            QuestionAttempt,
            and_(
                QuestionAttempt.checkpoint_id == VideoCheckpoint.id,
                QuestionAttempt.user_id == user_id,
                QuestionAttempt.source == AttemptSource.IN_VIDEO,
            ),
        )
        .where(VideoCheckpoint.lesson_id == lesson_id)
        .order_by(VideoCheckpoint.at_ms, VideoCheckpoint.id)
    )
    return [
        CheckpointMarker(
            id=checkpoint.id,
            at_ms=checkpoint.at_ms,
            state=state_of(attempt),
            allow_skip=checkpoint.allow_skip,
        )
        for checkpoint, _, _, attempt in rows
    ]


async def count_by_lesson(db: AsyncSession, course_id: uuid.UUID) -> dict[uuid.UUID, int]:
    """Checkpoints learners see, per video lesson of the course (the outline's "3 câu hỏi")."""
    rows = await db.execute(
        _only_visible(select(VideoCheckpoint.lesson_id, func.count()).select_from(VideoCheckpoint))
        .where(Lesson.course_id == course_id)
        .group_by(VideoCheckpoint.lesson_id)
    )
    return {lesson_id: count for lesson_id, count in rows}
