"""Tag Exams: thin HTTP layer. Handler names match operationId. No AI anywhere (NFR-AI-08)."""

from __future__ import annotations

import ipaddress
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.common.redis import get_redis
from xlearn_core.modules.exams import service
from xlearn_core.modules.exams.repository import MyExamsFilter
from xlearn_core.modules.exams.schemas import (
    ExamAnswerInput,
    ExamAnswerSaved,
    ExamAttemptResult,
    ExamAttemptView,
    ExamLearnerView,
    ExamResult,
    ExamState,
    MyExamsPage,
)
from xlearn_core.modules.exams.seb import SebRequest

router = APIRouter(tags=["Exams"])

Db = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]
ExamId = Annotated[uuid.UUID, Path(alias="examId")]
AttemptId = Annotated[uuid.UUID, Path(alias="attemptId")]


@router.get("/me/exams", operation_id="listMyExams", response_model=MyExamsPage)
async def list_my_exams(
    user: AuthenticatedUser,
    db: Db,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Annotated[str | None, Query(max_length=100)] = None,
    state: ExamState | None = None,
) -> MyExamsPage:
    flt = MyExamsFilter(q=clean_query(q), state=state)
    return await service.list_my_exams(db, user.user_id, flt, cursor=cursor, limit=limit)


@router.get("/exams/{examId}", operation_id="getExam", response_model=ExamLearnerView)
async def get_exam(
    user: AuthenticatedUser, db: Db, redis: RedisDep, exam_id: ExamId, request: Request
) -> ExamLearnerView:
    return await service.get_exam(db, redis, exam_id, user.user_id, SebRequest.of(request))


@router.post(
    "/exams/{examId}/attempts",
    operation_id="startExamAttempt",
    response_model=ExamAttemptView,
    status_code=201,
)
async def start_exam_attempt(
    user: AuthenticatedUser,
    db: Db,
    redis: RedisDep,
    exam_id: ExamId,
    request: Request,
    response: Response,
) -> ExamAttemptView:
    client_ip = _ip(request.client.host) if request.client else None
    attempt, created = await service.start_attempt(
        db, redis, user.user_id, exam_id, SebRequest.of(request), client_ip
    )
    if not created:
        response.status_code = 200
    return attempt


@router.get(
    "/exam-attempts/{attemptId}", operation_id="getExamAttempt", response_model=ExamAttemptView
)
async def get_exam_attempt(
    user: AuthenticatedUser, db: Db, redis: RedisDep, attempt_id: AttemptId, request: Request
) -> ExamAttemptView:
    return await service.get_attempt(db, redis, user.user_id, attempt_id, SebRequest.of(request))


@router.put(
    "/exam-attempts/{attemptId}/answers/{position}",
    operation_id="saveExamAnswer",
    response_model=ExamAnswerSaved,
)
async def save_exam_answer(
    user: AuthenticatedUser,
    db: Db,
    attempt_id: AttemptId,
    position: Annotated[int, Path(ge=1, le=1000)],
    answer: ExamAnswerInput,
    request: Request,
) -> ExamAnswerSaved:
    return await service.save_answer(
        db, user.user_id, attempt_id, position, answer, SebRequest.of(request)
    )


@router.post(
    "/exam-attempts/{attemptId}/submit", operation_id="submitExamAttempt", response_model=ExamResult
)
async def submit_exam_attempt(
    user: AuthenticatedUser, db: Db, redis: RedisDep, attempt_id: AttemptId, request: Request
) -> ExamResult:
    return await service.submit_attempt(db, redis, user.user_id, attempt_id, SebRequest.of(request))


@router.get(
    "/exam-attempts/{attemptId}/review",
    operation_id="getExamAttemptReview",
    response_model=ExamAttemptResult,
)
async def get_exam_attempt_review(
    user: AuthenticatedUser, db: Db, redis: RedisDep, attempt_id: AttemptId
) -> ExamAttemptResult:
    return await service.review_attempt(db, redis, user.user_id, attempt_id)


def _ip(host: str) -> str | None:
    """The address for exam_attempts.client_ip (inet); None when it is not one."""
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        return None
