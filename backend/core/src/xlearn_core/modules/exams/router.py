"""Tag Exams: thin HTTP layer. Handler names match operationId. No AI anywhere (NFR-AI-08)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.modules.exams import service
from xlearn_core.modules.exams.repository import MyExamsFilter
from xlearn_core.modules.exams.schemas import ExamLearnerView, ExamState, MyExamsPage
from xlearn_core.modules.exams.seb import SebRequest

router = APIRouter(tags=["Exams"])

Db = Annotated[AsyncSession, Depends(get_session)]
ExamId = Annotated[uuid.UUID, Path(alias="examId")]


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
    user: AuthenticatedUser, db: Db, exam_id: ExamId, request: Request
) -> ExamLearnerView:
    return await service.get_exam(db, exam_id, user.user_id, SebRequest.of(request))
