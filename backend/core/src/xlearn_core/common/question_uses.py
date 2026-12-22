"""Where the questions of a bank are used: quizzes, in-video questions and exams, with what is
still waiting for the next publishing. Shared by the Questions module (UC-19 step 5) and the
Lessons module (editing a question changes it everywhere)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import (
    CheckpointStatus,
    ContentStatus,
    Lesson,
    QuizSlot,
    VideoCheckpoint,
)
from xlearn_core.common.db.models.exam import Exam, ExamQuestion
from xlearn_core.common.schemas import ApiModel


class QuestionUseKind(StrEnum):
    QUIZ = "QUIZ"
    VIDEO = "VIDEO"
    EXAM = "EXAM"


class QuestionUse(ApiModel):
    kind: QuestionUseKind
    id: uuid.UUID  # of the lesson or the exam
    title: str


async def uses_of(
    db: AsyncSession, course_id: uuid.UUID | None, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[QuestionUse]]:
    """Each lesson and exam once per question. Questions drawn at random are not counted.
    ``course_id``: the course of the bank, whose lessons may hold drafts; none for the bank of an
    exam, whose questions are only ever in that exam (``== None`` finds no lesson)."""
    found: dict[uuid.UUID, dict[uuid.UUID, QuestionUse]] = defaultdict(dict)
    if not ids:
        return {}

    def add(
        question_id: uuid.UUID | None, kind: QuestionUseKind, id_: uuid.UUID, title: str
    ) -> None:
        if question_id in ids:
            assert question_id is not None
            found[question_id][id_] = QuestionUse(kind=kind, id=id_, title=title)

    for question_id, id_, title in await db.execute(
        select(QuizSlot.question_id, Lesson.id, Lesson.title)
        .join(Lesson, Lesson.id == QuizSlot.lesson_id)
        .where(QuizSlot.question_id.in_(ids), Lesson.status != ContentStatus.ARCHIVED)
        .order_by(Lesson.id)
    ):
        add(question_id, QuestionUseKind.QUIZ, id_, title)
    for id_, title, draft in await db.execute(
        select(Lesson.id, Lesson.title, Lesson.draft_quiz).where(
            Lesson.course_id == course_id,
            Lesson.status != ContentStatus.ARCHIVED,
            Lesson.draft_quiz.is_not(None),
        )
    ):
        for slot in (draft or {}).get("slots", ()):
            if slot["question_id"]:
                add(uuid.UUID(slot["question_id"]), QuestionUseKind.QUIZ, id_, title)
    for question_id, id_, title in await db.execute(
        select(VideoCheckpoint.question_id, Lesson.id, Lesson.title)
        .join(Lesson, Lesson.id == VideoCheckpoint.lesson_id)
        .where(
            VideoCheckpoint.question_id.in_(ids),
            VideoCheckpoint.status == CheckpointStatus.ACTIVE,
            Lesson.status != ContentStatus.ARCHIVED,
        )
        .order_by(Lesson.id)
    ):
        add(question_id, QuestionUseKind.VIDEO, id_, title)
    for id_, title, items in await db.execute(
        select(Lesson.id, Lesson.title, Lesson.draft_checkpoints).where(
            Lesson.course_id == course_id,
            Lesson.status != ContentStatus.ARCHIVED,
            Lesson.draft_checkpoints.is_not(None),
        )
    ):
        for item in items or ():
            if item["question_id"]:
                add(uuid.UUID(item["question_id"]), QuestionUseKind.VIDEO, id_, title)
    for question_id, id_, title in await db.execute(
        select(ExamQuestion.question_id, Exam.id, Exam.title)
        .join(Exam, Exam.id == ExamQuestion.exam_id)
        .where(ExamQuestion.question_id.in_(ids))
        .order_by(Exam.id)
    ):
        add(question_id, QuestionUseKind.EXAM, id_, title)
    return {question_id: list(uses.values()) for question_id, uses in found.items()}
