"""Answers to in-video questions (UC-05 step 5, 3b): learning.question_attempts, source IN_VIDEO.

The client makes the attempt id, so sending again after a lost response records nothing new.
Only the first answer of a checkpoint is kept; anything sent later gets that one back. Not
graded into anything: the result is for the learner and for question statistics (UC-21).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import lesson_completion, question_grading
from xlearn_core.common.db.models.bank import QuestionType
from xlearn_core.common.db.models.learning import (
    AttemptOutcome,
    AttemptSource,
    QuestionAttempt,
)
from xlearn_core.common.question_grading import KEYS
from xlearn_core.modules.quizzes.checkpoints import (
    answered_version,
    check_reached,
    feedback,
    find_answer,
    open_checkpoint,
    option_order,
)
from xlearn_core.modules.quizzes.schemas import AttemptFeedback, AttemptSubmit
from xlearn_shared.problem import ProblemError


async def answer(
    db: AsyncSession, user_id: uuid.UUID, checkpoint_id: uuid.UUID, body: AttemptSubmit
) -> tuple[AttemptFeedback, bool]:
    """The result, and whether this request recorded it."""
    oc = await open_checkpoint(db, user_id, checkpoint_id)
    # Two tabs answering at once: the second waits, then finds the first answer.
    await lesson_completion.lock_enrollments(db, user_id, [oc.checkpoint.lesson_id])
    earlier = await find_answer(db, user_id, checkpoint_id)
    if earlier is not None:
        result = feedback(oc, user_id, earlier, await answered_version(db, oc, earlier))
        await db.commit()
        return result, False
    check_reached(oc)
    if await db.get(QuestionAttempt, body.attempt_id) is not None:
        raise ProblemError(409, "CONFLICT", "Mã lượt trả lời đã được dùng")

    order = option_order(user_id, checkpoint_id, oc.version, oc.type)
    if body.skipped:
        if not oc.checkpoint.allow_skip:
            raise ProblemError(409, "CHECKPOINT_NOT_SKIPPABLE", "Câu hỏi này không thể bỏ qua")
        response, is_correct = None, None
    else:
        keys = sorted(body.selected_keys or ())
        if any(KEYS.index(key) >= len(order) for key in keys) or (
            oc.type != QuestionType.MULTI and len(keys) > 1
        ):
            raise ProblemError(400, "VALIDATION_FAILED", "Câu trả lời không hợp với câu hỏi")
        response = question_grading.with_option_ids({"selectedKeys": keys}, order)
        is_correct = question_grading.is_correct(oc.type, order, oc.version.options, None, response)

    recorded = QuestionAttempt(
        id=body.attempt_id,
        created_at=datetime.now(UTC),
        user_id=user_id,
        question_id=oc.checkpoint.question_id,
        question_version_id=oc.version.id,
        source=AttemptSource.IN_VIDEO,
        outcome=AttemptOutcome.SKIPPED if body.skipped else AttemptOutcome.ANSWERED,
        lesson_id=oc.checkpoint.lesson_id,
        checkpoint_id=checkpoint_id,
        response=response,
        is_correct=is_correct,
        response_time_ms=body.response_time_ms,
    )
    db.add(recorded)
    await db.commit()
    return feedback(oc, user_id, recorded, oc.version), True
