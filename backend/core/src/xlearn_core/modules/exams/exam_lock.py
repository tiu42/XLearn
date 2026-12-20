"""The Redis flag ``exam:active:{userId}`` (8.17, 10.8): set while the user has an exam attempt
in progress, so that the AI Gateway answers 423 (NFR-AI-08). The AI service cannot read schema
exam, so this flag is all it knows.

It expires on its own at the latest deadline of the user's attempts in progress, and is
rewritten from the database whenever one starts or ends. Best effort: Redis being down must
not stop a candidate from taking or submitting an exam; it is logged.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.exam import Exam, ExamAttempt
from xlearn_core.modules.exams import repository

log = logging.getLogger(__name__)


def key(user_id: uuid.UUID) -> str:
    return f"exam:active:{user_id}"


def deadline(attempt: ExamAttempt, exam: Exam) -> datetime:
    """When the attempt ends: its own deadline, or earlier if the exam closes first (closing it
    by hand writes close_at)."""
    if exam.close_at is not None and exam.close_at < attempt.deadline_at:
        return exam.close_at
    return attempt.deadline_at


async def refresh(db: AsyncSession, redis: Redis, user_id: uuid.UUID, now: datetime) -> None:
    """Sets the flag until the latest deadline among the user's attempts in progress, or
    removes it when there is none. Call after the transaction that changed them."""
    ends = [deadline(a, e) for a, e in await repository.in_progress(db, user_id)]
    ends = [end for end in ends if end > now]
    try:
        if ends:
            await redis.set(key(user_id), "1", exat=max(ends))
        else:
            await redis.delete(key(user_id))
    except RedisError:
        log.warning("exam lock not updated for user %s", user_id, exc_info=True)
