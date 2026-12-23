"""Submits quiz and exam attempts whose time is up (UC-08 3b, UC-11 4a), so that results,
completion and certificates do not wait for the learner to come back. Each attempt is handled
in its own transaction, the same way a read of the attempt would do it."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime

from redis.asyncio import Redis
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from xlearn_core.common.db.models.exam import Exam, ExamAttempt, ExamAttemptStatus
from xlearn_core.common.db.models.learning import QuizAttempt, QuizAttemptStatus
from xlearn_core.modules.exams import attempts as exam_attempts
from xlearn_core.modules.exams import exam_lock
from xlearn_core.modules.quizzes import attempts as quiz_attempts
from xlearn_shared.problem import ProblemError

log = logging.getLogger("xlearn_core.jobs.attempt_expiry")

BATCH = 200


async def run(
    sessions: async_sessionmaker[AsyncSession], redis: Redis | None, now: datetime
) -> int:
    """One round: how many attempts were submitted."""
    async with sessions() as db:
        quizzes = (
            await db.execute(
                select(QuizAttempt.id, QuizAttempt.user_id)
                .where(
                    QuizAttempt.status == QuizAttemptStatus.IN_PROGRESS,
                    QuizAttempt.deadline_at <= now,
                )
                .order_by(QuizAttempt.deadline_at)
                .limit(BATCH)
            )
        ).all()
        exams = (
            await db.execute(
                select(ExamAttempt.id, ExamAttempt.user_id)
                .join(Exam, Exam.id == ExamAttempt.exam_id)
                .where(
                    ExamAttempt.status == ExamAttemptStatus.IN_PROGRESS,
                    or_(ExamAttempt.deadline_at <= now, Exam.close_at <= now),
                )
                .order_by(ExamAttempt.deadline_at)
                .limit(BATCH)
            )
        ).all()
    done = 0
    for attempt_id, user_id in quizzes:
        done += await _quiz(sessions, user_id, attempt_id, now)
    for attempt_id, user_id in exams:
        done += await _exam(sessions, redis, user_id, attempt_id, now)
    return done


async def _quiz(
    sessions: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    now: datetime,
) -> int:
    async with sessions() as db:
        try:
            _, attempt = await quiz_attempts.open_attempt(db, user_id, attempt_id, now)
        except ProblemError as exc:
            # The learner may no longer open the lesson (removed): left for a later read.
            log.info("quiz attempt %s not submitted: %s", attempt_id, exc.code)
            return 0
        await db.commit()
        return int(attempt.status != QuizAttemptStatus.IN_PROGRESS)


async def _exam(
    sessions: async_sessionmaker[AsyncSession],
    redis: Redis | None,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    now: datetime,
) -> int:
    async with sessions() as db:
        try:
            opened = await exam_attempts.open_attempt(db, user_id, attempt_id, None, now, lock=True)
        except ProblemError as exc:
            log.info("exam attempt %s not submitted: %s", attempt_id, exc.code)
            return 0
        await db.commit()
        if redis is not None:
            await exam_lock.refresh(db, redis, user_id, now)
        return int(opened.attempt.status != ExamAttemptStatus.IN_PROGRESS)
