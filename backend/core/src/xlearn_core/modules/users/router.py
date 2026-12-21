"""Tag Users. Only the department list so far, which the course form needs (UC-15 step 1);
managing users and departments comes with UC-22."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.db.session import get_session
from xlearn_core.modules.users import service
from xlearn_core.modules.users.schemas import DepartmentOut

router = APIRouter(tags=["Users"])


@router.get("/departments", operation_id="listDepartments", response_model=list[DepartmentOut])
async def list_departments(
    _: Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))],
    db: Annotated[AsyncSession, Depends(get_session)],
    include_inactive: Annotated[bool, Query(alias="includeInactive")] = False,
) -> list[DepartmentOut]:
    return await service.list_departments(db, include_inactive=include_inactive)
