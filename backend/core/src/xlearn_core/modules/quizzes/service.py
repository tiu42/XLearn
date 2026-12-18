"""The quiz pages of a learner (UC-08): intro, the attempt being taken, the result."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.learning import (
    LessonProgress,
    ProgressStatus,
    QuizAttempt,
    QuizAttemptStatus,
)
from xlearn_core.modules.quizzes import (
    attempts,
    checkpoint_answers,
    checkpoints,
    repository,
    review,
)
from xlearn_core.modules.quizzes.attempts import OpenQuiz
from xlearn_core.modules.quizzes.schemas import (
    AttemptFeedback,
    AttemptSubmit,
    CheckpointQuestion,
    QuizAnswerInput,
    QuizAnswerSaved,
    QuizAttemptQuestion,
    QuizAttemptResult,
    QuizIntro,
)
from xlearn_core.modules.quizzes.schemas import QuizAttempt as QuizAttemptOut
from xlearn_shared.problem import ProblemError


async def get_intro(db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID) -> QuizIntro:
    now = attempts.now_utc()
    oq = await attempts.open_quiz(db, user_id, lesson_id)
    quiz = oq.quiz
    current = repository.in_progress(await repository.list_attempts(db, user_id, lesson_id))
    if current:
        await attempts.expire_if_due(db, oq, current, now)
        current = current if current.status == QuizAttemptStatus.IN_PROGRESS else None
    await db.commit()

    done = await repository.list_attempts(db, user_id, lesson_id)
    question_count, total_points = await repository.slot_totals(db, lesson_id)
    progress = await _progress(db, user_id, lesson_id)
    grade = progress.quiz_grade if progress else None
    reason = None if current else attempts.cannot_start(quiz, question_count, len(done), now)
    return QuizIntro(
        lesson_id=lesson_id,
        opens_at=quiz.opens_at,
        closes_at=quiz.closes_at,
        time_limit_minutes=quiz.time_limit_minutes,
        max_attempts=quiz.max_attempts,
        attempts_left=max(quiz.max_attempts - len(done), 0) if quiz.max_attempts else None,
        question_count=question_count,
        total_points=float(total_points),
        grading_method=quiz.grading_method,
        pass_score=float(quiz.pass_score),
        review_policy=quiz.review_policy,
        grade=float(grade) if grade is not None else None,
        passed=grade >= quiz.pass_score if grade is not None else None,
        in_progress_attempt_id=current.id if current else None,
        in_progress_deadline_at=current.deadline_at if current else None,
        server_now=now,
        can_start=reason is None,
        cannot_start_reason=reason,
        attempts=[review.attempt_row(a) for a in done],
    )


async def start_attempt(
    db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID
) -> tuple[QuizAttemptOut, bool]:
    attempt, created = await attempts.start(db, user_id, lesson_id)
    return await _attempt_out(db, attempt, attempts.now_utc()), created


async def get_attempt(
    db: AsyncSession, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> QuizAttemptOut:
    """A submitted attempt comes back with its status and no answers: the client moves on to
    the result."""
    now = attempts.now_utc()
    _, attempt = await attempts.open_attempt(db, user_id, attempt_id, now)
    await db.commit()
    return await _attempt_out(db, attempt, now)


async def save_answer(
    db: AsyncSession,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    position: int,
    answer: QuizAnswerInput,
) -> QuizAnswerSaved:
    saved_at = await attempts.save_answer(db, user_id, attempt_id, position, answer)
    return QuizAnswerSaved(saved_at=saved_at)


async def submit_attempt(
    db: AsyncSession, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> QuizAttemptResult:
    oq, attempt, now = await attempts.submit_by_learner(db, user_id, attempt_id)
    return await _result(db, oq, attempt, now)


async def review_attempt(
    db: AsyncSession, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> QuizAttemptResult:
    now = attempts.now_utc()
    oq, attempt = await attempts.open_attempt(db, user_id, attempt_id, now)
    await db.commit()
    if attempt.status == QuizAttemptStatus.IN_PROGRESS:
        raise ProblemError(409, "ATTEMPT_IN_PROGRESS", "Lượt làm chưa nộp")
    return await _result(db, oq, attempt, now)


async def _progress(
    db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID
) -> LessonProgress | None:
    return await db.get(LessonProgress, (user_id, lesson_id), populate_existing=True)


async def _attempt_out(db: AsyncSession, attempt: QuizAttempt, now: datetime) -> QuizAttemptOut:
    taking = attempt.status == QuizAttemptStatus.IN_PROGRESS
    rows = await repository.list_attempt_questions(db, attempt.id) if taking else []
    return QuizAttemptOut(
        id=attempt.id,
        lesson_id=attempt.lesson_id,
        attempt_no=attempt.attempt_no,
        status=attempt.status,
        started_at=attempt.started_at,
        deadline_at=attempt.deadline_at,
        server_now=now,
        last_saved_at=await repository.last_saved_at(db, attempt.id),
        questions=[
            QuizAttemptQuestion(
                position=aq.position,
                points=float(aq.points),
                question=review.learner_question(version, qtype, aq.option_order),
                response=review.response_out(aq.response),
                flagged=aq.flagged,
            )
            for aq, version, qtype in rows
        ],
    )


async def _result(
    db: AsyncSession, oq: OpenQuiz, attempt: QuizAttempt, now: datetime
) -> QuizAttemptResult:
    quiz = oq.quiz
    rows = await repository.list_attempt_questions(db, attempt.id)
    progress = await _progress(db, attempt.user_id, attempt.lesson_id)
    grade = progress.quiz_grade if progress else None
    available, available_at = review.availability(quiz, now)
    shown = available and quiz.review_show_correctness
    return QuizAttemptResult(
        attempt=review.attempt_row(attempt),
        lesson_completed=progress is not None and progress.status == ProgressStatus.COMPLETED,
        grade=float(grade) if grade is not None else None,
        passed=grade >= quiz.pass_score if grade is not None else None,
        pass_score=float(quiz.pass_score),
        grading_method=quiz.grading_method,
        attempts_used=len(await repository.list_attempts(db, attempt.user_id, attempt.lesson_id)),
        max_attempts=quiz.max_attempts,
        correct_count=sum(bool(aq.is_correct) for aq, _, _ in rows) if shown else None,
        question_count=len(rows),
        review_available=available,
        review_available_at=available_at,
        questions=review.review_questions(quiz, rows) if available else None,
    )


async def get_checkpoint_question(
    db: AsyncSession, user_id: uuid.UUID, checkpoint_id: uuid.UUID
) -> CheckpointQuestion:
    return await checkpoints.get_question(db, user_id, checkpoint_id)


async def answer_checkpoint(
    db: AsyncSession, user_id: uuid.UUID, checkpoint_id: uuid.UUID, body: AttemptSubmit
) -> tuple[AttemptFeedback, bool]:
    return await checkpoint_answers.answer(db, user_id, checkpoint_id, body)
