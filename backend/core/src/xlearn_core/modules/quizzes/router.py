"""Tag Quizzes: thin HTTP layer. Handler names match operationId. No AI here (10.6)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser
from xlearn_core.common.db.session import get_session
from xlearn_core.modules.quizzes import service
from xlearn_core.modules.quizzes.schemas import (
    AttemptFeedback,
    AttemptSubmit,
    CheckpointQuestion,
    QuizAnswerInput,
    QuizAnswerSaved,
    QuizAttempt,
    QuizAttemptResult,
    QuizIntro,
)

router = APIRouter(tags=["Quizzes"])

Db = Annotated[AsyncSession, Depends(get_session)]
LessonId = Annotated[uuid.UUID, Path(alias="lessonId")]
AttemptId = Annotated[uuid.UUID, Path(alias="attemptId")]
CheckpointId = Annotated[uuid.UUID, Path(alias="checkpointId")]


@router.get("/lessons/{lessonId}/quiz/intro", operation_id="getQuizIntro", response_model=QuizIntro)
async def get_quiz_intro(user: AuthenticatedUser, db: Db, lesson_id: LessonId) -> QuizIntro:
    return await service.get_intro(db, user.user_id, lesson_id)


@router.post(
    "/lessons/{lessonId}/quiz/attempts",
    operation_id="startQuizAttempt",
    response_model=QuizAttempt,
    status_code=201,
)
async def start_quiz_attempt(
    user: AuthenticatedUser, db: Db, response: Response, lesson_id: LessonId
) -> QuizAttempt:
    attempt, created = await service.start_attempt(db, user.user_id, lesson_id)
    if not created:
        response.status_code = 200
    return attempt


@router.get("/quiz-attempts/{attemptId}", operation_id="getQuizAttempt", response_model=QuizAttempt)
async def get_quiz_attempt(user: AuthenticatedUser, db: Db, attempt_id: AttemptId) -> QuizAttempt:
    return await service.get_attempt(db, user.user_id, attempt_id)


@router.put(
    "/quiz-attempts/{attemptId}/questions/{position}",
    operation_id="saveQuizAnswer",
    response_model=QuizAnswerSaved,
)
async def save_quiz_answer(
    user: AuthenticatedUser,
    db: Db,
    attempt_id: AttemptId,
    position: Annotated[int, Path(ge=1, le=1000)],
    answer: QuizAnswerInput,
) -> QuizAnswerSaved:
    return await service.save_answer(db, user.user_id, attempt_id, position, answer)


@router.post(
    "/quiz-attempts/{attemptId}/submit",
    operation_id="submitQuizAttempt",
    response_model=QuizAttemptResult,
)
async def submit_quiz_attempt(
    user: AuthenticatedUser, db: Db, attempt_id: AttemptId
) -> QuizAttemptResult:
    return await service.submit_attempt(db, user.user_id, attempt_id)


@router.get(
    "/quiz-attempts/{attemptId}/review",
    operation_id="reviewQuizAttempt",
    response_model=QuizAttemptResult,
)
async def review_quiz_attempt(
    user: AuthenticatedUser, db: Db, attempt_id: AttemptId
) -> QuizAttemptResult:
    return await service.review_attempt(db, user.user_id, attempt_id)


@router.get(
    "/video-checkpoints/{checkpointId}/question",
    operation_id="getCheckpointQuestion",
    response_model=CheckpointQuestion,
)
async def get_checkpoint_question(
    user: AuthenticatedUser, db: Db, checkpoint_id: CheckpointId
) -> CheckpointQuestion:
    return await service.get_checkpoint_question(db, user.user_id, checkpoint_id)


@router.post(
    "/video-checkpoints/{checkpointId}/attempts",
    operation_id="answerCheckpoint",
    response_model=AttemptFeedback,
    status_code=201,
)
async def answer_checkpoint(
    user: AuthenticatedUser,
    db: Db,
    response: Response,
    checkpoint_id: CheckpointId,
    body: AttemptSubmit,
) -> AttemptFeedback:
    result, created = await service.answer_checkpoint(db, user.user_id, checkpoint_id, body)
    if not created:
        response.status_code = 200
    return result
