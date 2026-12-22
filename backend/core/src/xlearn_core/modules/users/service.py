"""Departments and instructors, read only so far (UC-22 manages them)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.modules.users import repository
from xlearn_core.modules.users.schemas import DepartmentOut, InstructorOut, JobTitleOut


async def list_departments(db: AsyncSession, *, include_inactive: bool) -> list[DepartmentOut]:
    return [
        DepartmentOut(
            id=d.id,
            parent_id=d.parent_id,
            code=d.code,
            name=d.name,
            is_active=d.is_active,
            user_count=user_count,
            child_count=child_count,
        )
        for d, user_count, child_count in await repository.list_departments(
            db, include_inactive=include_inactive
        )
    ]


async def list_instructors(db: AsyncSession, q: str | None, *, limit: int) -> list[InstructorOut]:
    return [
        InstructorOut(
            id=u.id,
            full_name=u.full_name,
            email=u.email,
            department_name=department,
            can_own=can_own,
        )
        for u, department, can_own in await repository.list_instructors(db, q, limit=limit)
    ]


async def list_job_titles(db: AsyncSession, *, include_inactive: bool) -> list[JobTitleOut]:
    return [
        JobTitleOut(id=j.id, code=j.code, name=j.name, is_active=j.is_active, user_count=n)
        for j, n in await repository.list_job_titles(db, include_inactive=include_inactive)
    ]
