"""Tag Enrollment & Progress: thin HTTP layer. Handler names match operationId."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.models.learning import EnrollmentType, ProgressStatus
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.modules.learning import service
from xlearn_core.modules.learning.repository import MyEnrollmentsFilter
from xlearn_core.modules.learning.schemas import MyEnrollmentsPage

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
