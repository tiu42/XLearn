"""Editing a quiz (UC-16 step 3): settings and questions are read and saved with the lesson, as a
draft (common/draft_quiz.py)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.bank import Question, QuestionVersion
from xlearn_core.common.db.models.content import Lesson, LessonType, Topic
from xlearn_core.common.db.models.learning import QuizAttempt
from xlearn_core.common.draft_quiz import (
    DraftSlot,
    QuizDraft,
    askable,
    attempted,
    current,
    dump,
    published,
    topic_supply,
)
from xlearn_core.modules.quizzes.authoring_schemas import (
    AuthoringQuiz,
    AuthoringSlot,
    ShortTopic,
    SlotQuestion,
)
from xlearn_shared.problem import FieldError, ProblemError


def _invalid(field: str, code: str) -> ProblemError:
    return ProblemError(
        400,
        "VALIDATION_FAILED",
        "Dữ liệu không hợp lệ",
        errors=[FieldError(field=field, code=code)],
    )


async def view(db: AsyncSession, lesson: Lesson) -> AuthoringQuiz | None:
    quiz = await current(db, lesson)
    if quiz is None:
        return None
    fixed = [slot.question_id for slot in quiz.slots if slot.question_id]
    questions = {
        id_: (SlotQuestion(type=qtype, stem=stem), bool(usable))
        for id_, qtype, stem, usable in await db.execute(
            select(Question.id, Question.type, QuestionVersion.stem, askable(lesson.course_id))
            .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
            .where(Question.id.in_(fixed))
        )
    }
    supply = await topic_supply(db, lesson.course_id, quiz.slots)
    topics = {
        id_: name
        for id_, name in await db.execute(select(Topic.id, Topic.name).where(Topic.id.in_(supply)))
    }

    def slot_view(slot: DraftSlot) -> AuthoringSlot:
        question, usable = (
            questions.get(slot.question_id, (None, False)) if slot.question_id else (None, True)
        )
        return AuthoringSlot(
            question_id=slot.question_id,
            topic_id=slot.topic_id,
            points=slot.points,
            question=question,
            topic_name=topics.get(slot.topic_id) if slot.topic_id else None,
            is_usable=usable,
        )

    attempts, users = (
        await db.execute(
            select(func.count(), func.count(QuizAttempt.user_id.distinct())).where(
                QuizAttempt.lesson_id == lesson.id
            )
        )
    ).one()
    return AuthoringQuiz(
        settings=quiz.settings,
        slots=[slot_view(slot) for slot in quiz.slots],
        total_points=float(quiz.total_points),
        attempt_count=attempts,
        attempt_user_count=users,
        short_topics=[
            ShortTopic(
                topic_id=topic_id,
                topic_name=topics.get(topic_id, ""),
                needed=needed,
                available=available,
            )
            for topic_id, (needed, available) in supply.items()
            if available < needed
        ],
    )


async def save(db: AsyncSession, lesson: Lesson, sent: QuizDraft) -> None:
    """Replaces the draft; learners keep what is published. A topic short of questions is only
    a warning here (``view``): publishing refuses it."""
    live = await published(db, lesson.id) if lesson.type == LessonType.QUIZ else None
    before = await current(db, lesson)
    if live is None or before is None:
        raise _invalid("quiz", "NOT_A_QUIZ_LESSON")
    if await attempted(db, [lesson.id]):
        if sent.slots != live.slots:
            raise ProblemError(
                409, "QUIZ_HAS_ATTEMPTS", "Quiz đã có lượt làm nên không đổi được câu hỏi"
            )
    else:
        await _check_slots(db, lesson, before, sent)
    if sent.settings.pass_score > sent.total_points:
        raise _invalid("quiz.settings.passScore", "ABOVE_TOTAL")
    lesson.draft_quiz = None if sent == live else dump(sent)


async def _check_slots(
    db: AsyncSession, lesson: Lesson, before: QuizDraft, sent: QuizDraft
) -> None:
    fixed = [slot.question_id for slot in sent.slots if slot.question_id]
    if len(set(fixed)) < len(fixed):
        raise ProblemError(422, "QUESTION_ALREADY_USED", "Mỗi câu hỏi chỉ thêm vào quiz một lần")
    usable = set(
        await db.scalars(
            select(Question.id).where(Question.id.in_(fixed), askable(lesson.course_id))
        )
    )
    # One retired since may stay until its instructor takes it away.
    kept = {slot.question_id for slot in before.slots}
    if any(id_ not in usable and id_ not in kept for id_ in fixed):
        raise ProblemError(422, "QUESTION_NOT_ELIGIBLE", "Có câu hỏi không dùng được trong quiz")
    wanted = {slot.topic_id for slot in sent.slots if slot.topic_id}
    known = set(
        await db.scalars(
            select(Topic.id).where(Topic.id.in_(wanted), Topic.course_id == lesson.course_id)
        )
    )
    if wanted - known:
        raise _invalid("quiz.slots", "UNKNOWN_TOPIC")
