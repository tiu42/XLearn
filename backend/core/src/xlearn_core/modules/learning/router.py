"""Tag Enrollment & Progress: thin HTTP layer. Handler names match operationId."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.models.learning import EnrollmentType, ProgressStatus
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.modules.learning import events, service
from xlearn_core.modules.learning.repository import MyEnrollmentsFilter
from xlearn_core.modules.learning.schemas import (
    EnrollmentOut,
    LearningEventBatch,
    LearningEventResult,
    MyEnrollmentsPage,
)

router = APIRouter(tags=["Enrollment & Progress"])

Db = Annotated[AsyncSession, Depends(get_session)]


@router.get("/me/enrollments", operation_id="listMyEnrollments", response_model=MyEnrollmentsPage)
async def list_my_enrollments(
    user: AuthenticatedUser,
    db: Db,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: ProgressStatus | None = None,
    type: EnrollmentType | None = None,
) -> MyEnrollmentsPage:
    flt = MyEnrollmentsFilter(q=clean_query(q), status=status, type=type)
    return await service.list_my_enrollments(db, user.user_id, flt, cursor=cursor, limit=limit)


@router.post(
    "/courses/{courseId}/enrollments",
    operation_id="enrollCourse",
    response_model=EnrollmentOut,
    status_code=201,
)
async def enroll_course(
    user: AuthenticatedUser,
    db: Db,
    response: Response,
    course_id: Annotated[uuid.UUID, Path(alias="courseId")],
) -> EnrollmentOut:
    enrollment, created = await service.enroll(db, user.user_id, course_id)
    if not created:
        response.status_code = 200
    return enrollment


@router.post(
    "/learning-events", operation_id="postLearningEvents", response_model=LearningEventResult
)
async def post_learning_events(
    user: AuthenticatedUser, db: Db, batch: LearningEventBatch
) -> LearningEventResult:
    return await events.record(db, user.user_id, batch.events)
