"""Tag Users. Only the departments and instructors that managing a course needs (UC-15);
managing users and departments comes with UC-22."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, LimitParam
from xlearn_core.modules.users import service
from xlearn_core.modules.users.schemas import DepartmentOut, InstructorOut

router = APIRouter(tags=["Users"])


@router.get("/departments", operation_id="listDepartments", response_model=list[DepartmentOut])
async def list_departments(
    _: Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))],
    db: Annotated[AsyncSession, Depends(get_session)],
    include_inactive: Annotated[bool, Query(alias="includeInactive")] = False,
) -> list[DepartmentOut]:
    return await service.list_departments(db, include_inactive=include_inactive)


@router.get("/instructors", operation_id="listInstructors", response_model=list[InstructorOut])
async def list_instructors(
    _: Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))],
    db: Annotated[AsyncSession, Depends(get_session)],
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: LimitParam = DEFAULT_LIMIT,
) -> list[InstructorOut]:
    return await service.list_instructors(db, clean_query(q), limit=limit)
