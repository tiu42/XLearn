"""Tag Exams: thin HTTP layer. Handler names match operationId. No AI anywhere (NFR-AI-08)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.modules.exams import service
from xlearn_core.modules.exams.repository import MyExamsFilter
from xlearn_core.modules.exams.schemas import ExamState, MyExamsPage

router = APIRouter(tags=["Exams"])

Db = Annotated[AsyncSession, Depends(get_session)]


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
