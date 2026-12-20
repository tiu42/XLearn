"""In-video questions as a learner meets them (UC-05 steps 4–5, 4a).

The question of a checkpoint is given out only once the learner has watched up to it (8.5), so
the questions of a lesson cannot all be fetched beforehand. A lesson that lets learners seek
ahead, or one already finished, lets them reach any checkpoint, so there it is not checked
(18/12/2026).

Options are shuffled per learner and checkpoint, the same way every time, so the keys of the
question shown and of the answer sent always agree, with nothing stored in between.
"""

from __future__ import annotations

import hashlib
import random
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import video_checkpoints
from xlearn_core.common.db.models.bank import QuestionType, QuestionVersion
from xlearn_core.common.db.models.content import LessonType, VideoCheckpoint
from xlearn_core.common.db.models.learning import (
    AttemptOutcome,
    AttemptSource,
    ProgressStatus,
    QuestionAttempt,
)
from xlearn_core.common.lesson_access import OpenLesson, open_lesson
from xlearn_core.modules.quizzes import grading
from xlearn_core.modules.quizzes.attempts import SHUFFLED_TYPES
from xlearn_core.modules.quizzes.review import learner_question
from xlearn_core.modules.quizzes.schemas import KEYS, AttemptFeedback, CheckpointQuestion
from xlearn_shared.problem import ProblemError

# The question may be fetched this long before its point: the player reports late (8.5).
REACH_MARGIN_MS = 3_000


@dataclass(frozen=True)
class OpenCheckpoint:
    opened: OpenLesson
    checkpoint: VideoCheckpoint
    type: QuestionType
    version: QuestionVersion  # the current one


async def open_checkpoint(
    db: AsyncSession, user_id: uuid.UUID, checkpoint_id: uuid.UUID
) -> OpenCheckpoint:
    """The checkpoint if the learner may see it: one hidden from learners answers 404."""
    row = (
        await db.execute(video_checkpoints.visible().where(VideoCheckpoint.id == checkpoint_id))
    ).one_or_none()
    if row is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy câu hỏi")
    checkpoint, qtype, version = row
    opened = await open_lesson(db, user_id, checkpoint.lesson_id)
    if opened.lesson.type != LessonType.VIDEO:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy câu hỏi")
    return OpenCheckpoint(opened, checkpoint, qtype, version)


def check_reached(oc: OpenCheckpoint) -> None:
    lesson, progress = oc.opened.lesson, oc.opened.progress
    if lesson.allow_seek_forward or (progress and progress.status == ProgressStatus.COMPLETED):
        return
    furthest = progress.max_position_ms if progress else 0
    if furthest < oc.checkpoint.at_ms - REACH_MARGIN_MS:
        raise ProblemError(409, "CHECKPOINT_NOT_REACHED", "Bạn chưa xem tới câu hỏi này")


def option_order(
    user_id: uuid.UUID, checkpoint_id: uuid.UUID, version: QuestionVersion, qtype: QuestionType
) -> list[str]:
    """Option ids in the order this learner sees them; Đúng / Sai keep theirs."""
    order = [str(option["id"]) for option in version.options or ()][: len(KEYS)]
    if qtype in SHUFFLED_TYPES:
        seed = hashlib.sha256(f"{user_id}:{checkpoint_id}:{version.id}".encode()).digest()
        random.Random(seed).shuffle(order)
    return order


async def find_answer(
    db: AsyncSession, user_id: uuid.UUID, checkpoint_id: uuid.UUID
) -> QuestionAttempt | None:
    """The first answer, the only one kept (UC-05 4a)."""
    return await db.scalar(
        select(QuestionAttempt).where(
            QuestionAttempt.user_id == user_id,
            QuestionAttempt.checkpoint_id == checkpoint_id,
            QuestionAttempt.source == AttemptSource.IN_VIDEO,
        )
    )


async def answered_version(
    db: AsyncSession, oc: OpenCheckpoint, answer: QuestionAttempt
) -> QuestionVersion:
    """The version the learner answered: the question may have been edited since."""
    if answer.question_version_id == oc.version.id:
        return oc.version
    version = await db.get(QuestionVersion, answer.question_version_id)
    assert version is not None
    return version


def feedback(
    oc: OpenCheckpoint, user_id: uuid.UUID, answer: QuestionAttempt, version: QuestionVersion
) -> AttemptFeedback:
    skipped = answer.outcome == AttemptOutcome.SKIPPED
    order = option_order(user_id, oc.checkpoint.id, version, oc.type)
    return AttemptFeedback(
        attempt_id=answer.id,
        skipped=skipped,
        is_correct=answer.is_correct,
        selected_keys=list((answer.response or {}).get("selectedKeys") or ()),
        correct_keys=[] if skipped else grading.correct_keys(order, version.options or ()),
        explanation=version.explanation if oc.checkpoint.show_explanation and not skipped else None,
    )


async def get_question(
    db: AsyncSession, user_id: uuid.UUID, checkpoint_id: uuid.UUID
) -> CheckpointQuestion:
    """UC-05 step 4; with the earlier result when there is one (4a)."""
    oc = await open_checkpoint(db, user_id, checkpoint_id)
    answer = await find_answer(db, user_id, checkpoint_id)
    if answer is None:  # one answered was reached, even if the checkpoint moved since
        check_reached(oc)
    version = await answered_version(db, oc, answer) if answer else oc.version
    return CheckpointQuestion(
        checkpoint_id=checkpoint_id,
        at_ms=oc.checkpoint.at_ms,
        allow_skip=oc.checkpoint.allow_skip,
        question=learner_question(
            version, oc.type, option_order(user_id, checkpoint_id, version, oc.type)
        ),
        previous=feedback(oc, user_id, answer, version) if answer else None,
    )
