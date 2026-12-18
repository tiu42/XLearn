"""Quiz attempts (UC-08 steps 2–6): fixing the questions, saving answers, submitting.

Nothing runs on a timer yet (18/12/2026): an attempt past its deadline is submitted the next
time anything reads or writes it (``expire_if_due``), with the answers saved before the
deadline. A Core Worker job (attempt_expiry) joins this when UC-21's reports need it.
"""

from __future__ import annotations

import random
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import lesson_completion
from xlearn_core.common.db.models.bank import QuestionType
from xlearn_core.common.db.models.content import LessonType, Quiz, QuizSlot, QuizSlotKind
from xlearn_core.common.db.models.learning import (
    AttemptOutcome,
    AttemptSource,
    QuestionAttempt,
    QuizAttempt,
    QuizAttemptQuestion,
    QuizAttemptStatus,
)
from xlearn_core.common.lesson_access import OpenLesson, open_lesson
from xlearn_core.modules.quizzes import grading, repository
from xlearn_core.modules.quizzes.repository import Drawn
from xlearn_core.modules.quizzes.schemas import KEYS, CannotStartReason, QuizAnswerInput
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import ProblemError

_rng = random.SystemRandom()
CHOICE_TYPES = frozenset({QuestionType.SINGLE, QuestionType.MULTI, QuestionType.TRUE_FALSE})
SHUFFLED_TYPES = frozenset({QuestionType.SINGLE, QuestionType.MULTI})  # not Đúng / Sai


@dataclass(frozen=True)
class OpenQuiz:
    opened: OpenLesson
    quiz: Quiz


def now_utc() -> datetime:
    return datetime.now(UTC)


async def open_quiz(db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID) -> OpenQuiz:
    """The quiz with the caller's enrollment locked, so that two requests of the same learner
    cannot both start an attempt or both grade one."""
    await lesson_completion.lock_enrollments(db, user_id, [lesson_id])
    opened = await open_lesson(db, user_id, lesson_id)
    quiz = (
        await repository.find_quiz(db, lesson_id) if opened.lesson.type == LessonType.QUIZ else None
    )
    if quiz is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy bài quiz")
    return OpenQuiz(opened, quiz)


async def open_attempt(
    db: AsyncSession, user_id: uuid.UUID, attempt_id: uuid.UUID, now: datetime
) -> tuple[OpenQuiz, QuizAttempt]:
    """The caller's attempt, submitted first if its time is up. Someone else's answers 404."""
    lesson_id = await repository.find_attempt_lesson(db, user_id, attempt_id)
    if lesson_id is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy lượt làm")
    oq = await open_quiz(db, user_id, lesson_id)
    attempt = await repository.find_attempt(db, attempt_id)
    assert attempt is not None
    await expire_if_due(db, oq, attempt, now)
    return oq, attempt


async def expire_if_due(
    db: AsyncSession, oq: OpenQuiz, attempt: QuizAttempt, now: datetime
) -> None:
    """UC-08 3b: time is up, so the attempt is submitted as it was at the deadline."""
    deadline = attempt.deadline_at
    if attempt.status == QuizAttemptStatus.IN_PROGRESS and deadline and now >= deadline:
        await submit(db, oq, attempt, submitted_at=deadline, auto=True, now=now)


def cannot_start(
    quiz: Quiz, question_count: int, attempts_used: int, now: datetime
) -> CannotStartReason | None:
    """Why a new attempt cannot start (UC-08 1a), if it cannot."""
    if question_count == 0:
        return CannotStartReason.NO_QUESTIONS
    if quiz.opens_at and now < quiz.opens_at:
        return CannotStartReason.NOT_OPEN_YET
    if quiz.closes_at and now >= quiz.closes_at:
        return CannotStartReason.CLOSED
    if quiz.max_attempts is not None and attempts_used >= quiz.max_attempts:
        return CannotStartReason.NO_ATTEMPTS_LEFT
    return None


async def start(
    db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID
) -> tuple[QuizAttempt, bool]:
    """The attempt in progress if there is one (1b), else a new one; and whether it is new."""
    now = now_utc()
    oq = await open_quiz(db, user_id, lesson_id)
    attempts = await repository.list_attempts(db, user_id, lesson_id)
    current = repository.in_progress(attempts)
    if current:
        await expire_if_due(db, oq, current, now)
        if current.status == QuizAttemptStatus.IN_PROGRESS:
            await db.commit()
            return current, False

    slots = await repository.list_slots(db, lesson_id)
    reason = cannot_start(oq.quiz, len(slots), len(attempts), now)
    if reason is not None:
        await db.commit()  # keeps an attempt that expired just now
        _refuse(reason)
    paper, missing = await _draw(db, oq.opened.lesson.course_id, slots)
    if not paper:
        await db.commit()
        raise ProblemError(422, "NOT_ENOUGH_QUESTIONS", "Bài quiz chưa có câu hỏi nào dùng được")
    if oq.quiz.shuffle_questions:
        _rng.shuffle(paper)

    attempt = QuizAttempt(
        id=uuid7(),
        user_id=user_id,
        lesson_id=lesson_id,
        enrollment_id=oq.opened.enrollment.id,
        attempt_no=len(attempts) + 1,
        status=QuizAttemptStatus.IN_PROGRESS,
        started_at=now,
        deadline_at=_deadline(oq.quiz, now),
        max_score=sum((slot.points for slot, _ in paper), Decimal(0)),
        missing_slots=missing,
    )
    db.add(attempt)
    await db.flush()
    for position, (slot, drawn) in enumerate(paper, start=1):
        db.add(
            QuizAttemptQuestion(
                attempt_id=attempt.id,
                position=position,
                slot_id=slot.id,
                question_id=drawn.question_id,
                question_version_id=drawn.version.id,
                points=slot.points,
                option_order=_option_order(oq.quiz, drawn),
            )
        )
    await lesson_completion.touch(db, oq.opened, now)
    await db.commit()
    return attempt, True


def _refuse(reason: CannotStartReason) -> None:
    if reason == CannotStartReason.NO_ATTEMPTS_LEFT:
        raise ProblemError(409, "NO_ATTEMPTS_LEFT", "Bạn đã dùng hết số lượt làm bài")
    if reason == CannotStartReason.NO_QUESTIONS:
        raise ProblemError(422, "NOT_ENOUGH_QUESTIONS", "Bài quiz chưa có câu hỏi")
    title = "Bài quiz chưa mở" if reason == CannotStartReason.NOT_OPEN_YET else "Bài quiz đã đóng"
    raise ProblemError(422, "QUIZ_NOT_OPEN", title)


def _deadline(quiz: Quiz, now: datetime) -> datetime | None:
    ends = [quiz.closes_at] if quiz.closes_at else []
    if quiz.time_limit_minutes:
        ends.append(now + timedelta(minutes=quiz.time_limit_minutes))
    return min(ends) if ends else None


async def _draw(
    db: AsyncSession, course_id: uuid.UUID, slots: list[QuizSlot]
) -> tuple[list[tuple[QuizSlot, Drawn]], int]:
    """The questions of a new attempt in slot order, and how many slots stayed empty: fixed
    questions no longer APPROVED, topics short of questions (UC-08 2a). No question twice."""
    fixed = await repository.eligible_questions(
        db, course_id, [s.question_id for s in slots if s.question_id]
    )
    used = set(fixed)
    needed = Counter(s.topic_id for s in slots if s.kind == QuizSlotKind.RANDOM and s.topic_id)
    drawn: dict[uuid.UUID, list[Drawn]] = {}
    for topic_id, count in needed.items():  # in the order the topics first appear
        drawn[topic_id] = await repository.draw_from_topic(db, course_id, topic_id, count, used)
        used.update(d.question_id for d in drawn[topic_id])

    paper: list[tuple[QuizSlot, Drawn]] = []
    for slot in slots:
        pick = (
            fixed.get(slot.question_id)
            if slot.question_id
            else (drawn[slot.topic_id].pop() if slot.topic_id and drawn[slot.topic_id] else None)
        )
        if pick is not None:
            paper.append((slot, pick))
    return paper, len(slots) - len(paper)


def _option_order(quiz: Quiz, drawn: Drawn) -> list[str] | None:
    if drawn.type not in CHOICE_TYPES:
        return None
    order = [str(option["id"]) for option in drawn.version.options or ()][: len(KEYS)]
    if quiz.shuffle_options and drawn.type in SHUFFLED_TYPES:
        _rng.shuffle(order)
    return order


async def save_answer(
    db: AsyncSession,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    position: int,
    answer: QuizAnswerInput,
) -> datetime:
    """UC-08 step 3. Overwrites, so sending the same answer twice is harmless."""
    now = now_utc()
    _, attempt = await open_attempt(db, user_id, attempt_id, now)
    if attempt.status != QuizAttemptStatus.IN_PROGRESS:
        await db.commit()
        raise ProblemError(409, "ATTEMPT_CLOSED", "Lượt làm đã kết thúc")
    found = await repository.find_attempt_question(db, attempt.id, position)
    if found is None:
        raise ProblemError(404, "NOT_FOUND", "Không có câu này trong lượt làm")
    question, qtype = found
    if "response" in answer.model_fields_set:
        question.response = _checked_response(answer, qtype, len(question.option_order or ()))
    if answer.flagged is not None:
        question.flagged = answer.flagged
    question.saved_at = now
    await db.commit()
    return now


def _checked_response(
    answer: QuizAnswerInput, qtype: QuestionType, option_count: int
) -> dict[str, Any] | None:
    """The answer as stored; an empty one is no answer."""
    response = answer.response
    if response is None:
        return None
    invalid = ProblemError(400, "VALIDATION_FAILED", "Câu trả lời không hợp với loại câu hỏi")
    if qtype in grading.TEXT_TYPES:
        if response.selected_keys is not None:
            raise invalid
        text = (response.text_answer or "").strip()
        return {"textAnswer": text} if text else None
    if response.text_answer is not None:
        raise invalid
    keys = sorted(response.selected_keys or ())
    if any(KEYS.index(key) >= option_count for key in keys):
        raise invalid
    if qtype != QuestionType.MULTI and len(keys) > 1:
        raise invalid
    return {"selectedKeys": keys} if keys else None


async def submit(
    db: AsyncSession,
    oq: OpenQuiz,
    attempt: QuizAttempt,
    *,
    submitted_at: datetime,
    auto: bool,
    now: datetime,
) -> None:
    """Grades the attempt (step 5), then the quiz (step 6). The caller commits."""
    total = Decimal(0)
    for aq, version, qtype in await repository.list_attempt_questions(db, attempt.id):
        aq.is_correct = grading.is_correct(
            qtype, aq.option_order, version.options, version.accepted_answers, aq.response
        )
        aq.score = aq.points if aq.is_correct else Decimal(0)
        total += aq.score
        # D-19: with the in-video answers, for the statistics of each question (UC-21).
        db.add(
            QuestionAttempt(
                id=uuid7(),
                created_at=submitted_at,
                user_id=attempt.user_id,
                question_id=aq.question_id,
                question_version_id=aq.question_version_id,
                source=AttemptSource.QUIZ,
                outcome=AttemptOutcome.ANSWERED,
                lesson_id=attempt.lesson_id,
                quiz_attempt_id=attempt.id,
                response=grading.with_option_ids(aq.response, aq.option_order),
                is_correct=aq.is_correct,
            )
        )
    attempt.status = QuizAttemptStatus.SUBMITTED
    attempt.submitted_at = submitted_at
    attempt.auto_submitted = auto
    attempt.score = total
    attempt.passed = total >= oq.quiz.pass_score
    await db.flush()

    attempts = await repository.list_attempts(db, attempt.user_id, attempt.lesson_id)
    scores = [
        a.score for a in attempts if a.status == QuizAttemptStatus.SUBMITTED and a.score is not None
    ]
    progress = await lesson_completion.touch(db, oq.opened, now)
    progress.quiz_grade = grading.quiz_grade(oq.quiz.grading_method, scores)
    if progress.quiz_grade is not None and progress.quiz_grade >= oq.quiz.pass_score:
        await lesson_completion.complete(db, oq.opened, progress, now)
    await db.flush()


async def submit_by_learner(
    db: AsyncSession, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> tuple[OpenQuiz, QuizAttempt, datetime]:
    """UC-08 step 4. Submitting an attempt already submitted (another tab, time up) is not an
    error: the learner gets its result."""
    now = now_utc()
    oq, attempt = await open_attempt(db, user_id, attempt_id, now)
    if attempt.status == QuizAttemptStatus.IN_PROGRESS:
        await submit(db, oq, attempt, submitted_at=now, auto=False, now=now)
    await db.commit()
    return oq, attempt, now
