"""Bringing the draft of a quiz to learners (UC-15 step 6, UC-16 step 3). The Courses module
calls it with every enrollment of the course locked: nobody starts or submits meanwhile."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import draft_quiz
from xlearn_core.common.db.models.content import Lesson, Quiz, QuizSlot
from xlearn_core.common.db.models.learning import (
    LessonProgress,
    ProgressStatus,
    QuizAttempt,
    QuizAttemptStatus,
)
from xlearn_core.modules.quizzes.grading import quiz_grade
from xlearn_shared.ids import uuid7


async def publish(db: AsyncSession, lesson: Lesson, user_id: uuid.UUID, now: datetime) -> bool:
    """True when there was a draft. The caller recounts the course and commits."""
    draft = draft_quiz.load(lesson)
    if draft is None:
        return False
    quiz = await db.get(Quiz, lesson.id, populate_existing=True)
    assert quiz is not None  # every QUIZ lesson has one
    for name in draft_quiz.QuizSettings.model_fields:
        setattr(quiz, name, getattr(draft.settings, name))
    quiz.updated_by = user_id
    quiz.updated_at = now
    lesson.draft_quiz = None
    if await draft_quiz.attempted(db, [lesson.id]):
        await _grade_again(db, quiz, now)  # its questions are locked (UC-16 3b)
        return True
    await db.execute(delete(QuizSlot).where(QuizSlot.lesson_id == lesson.id))
    for position, slot in enumerate(draft.slots, 1):
        db.add(
            QuizSlot(
                id=uuid7(),
                lesson_id=lesson.id,
                position=position,
                kind=slot.kind,
                question_id=slot.question_id,
                topic_id=slot.topic_id,
                points=slot.points,
            )
        )
    await db.flush()
    return True


async def _grade_again(db: AsyncSession, quiz: Quiz, now: datetime) -> None:
    """The scores of the attempts stay; what they are worth follows the new grading method and
    pass score. A finished lesson stays finished."""
    scores: dict[uuid.UUID, list[Decimal]] = defaultdict(list)
    for attempt in await db.scalars(
        select(QuizAttempt)
        .where(
            QuizAttempt.lesson_id == quiz.lesson_id,
            QuizAttempt.status == QuizAttemptStatus.SUBMITTED,
        )
        .order_by(QuizAttempt.attempt_no)
        .execution_options(populate_existing=True)
    ):
        assert attempt.score is not None  # graded when submitted
        attempt.passed = attempt.score >= quiz.pass_score
        scores[attempt.user_id].append(attempt.score)
    for progress in await db.scalars(
        select(LessonProgress)
        .where(LessonProgress.lesson_id == quiz.lesson_id, LessonProgress.user_id.in_(scores))
        .execution_options(populate_existing=True)
    ):
        grade = quiz_grade(quiz.grading_method, scores[progress.user_id])
        progress.quiz_grade = grade
        if (
            grade is not None
            and grade >= quiz.pass_score
            and progress.status != ProgressStatus.COMPLETED
        ):
            progress.status = ProgressStatus.COMPLETED
            progress.completed_at = now
    await db.flush()
