"""Departments, read only so far (UC-22 manages them)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.modules.users import repository
from xlearn_core.modules.users.schemas import DepartmentOut


async def list_departments(db: AsyncSession, *, include_inactive: bool) -> list[DepartmentOut]:
    return [
        DepartmentOut(
            id=d.id, parent_id=d.parent_id, code=d.code, name=d.name, is_active=d.is_active
        )
        for d in await repository.list_departments(db, include_inactive=include_inactive)
    ]
