"""Departments (a tree) and job titles (a flat list), managed by the admin (UC-22 step 1).

Codes are upper-cased and unique; they are what the Excel import names. Stopping a department
or a job title that still has active users is refused (1a), as is stopping a department with
active departments below it, so nobody is left in a stopped place.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from xlearn_core.common import audit, standing_assignments
from xlearn_core.common.db.models.core import Department, JobTitle, User, UserStatus
from xlearn_core.common.departments import with_below
from xlearn_core.modules.users.schemas import (
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    JobTitleCreate,
    JobTitleOut,
    JobTitleUpdate,
)
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError


def _problem(status: int, code: str, title: str, field: str | None = None) -> ProblemError:
    return ProblemError(
        status, code, title, errors=[FieldError(field=field, code=code)] if field else None
    )


async def _active_users(
    db: AsyncSession, column: InstrumentedAttribute[uuid.UUID | None], value: uuid.UUID
) -> int:
    return (
        await db.scalar(
            select(func.count()).where(column == value, User.status == UserStatus.ACTIVE)
        )
        or 0
    )


# --- Departments ---------------------------------------------------------------------------


async def _department_out(db: AsyncSession, d: Department) -> DepartmentOut:
    children = await db.scalar(select(func.count()).where(Department.parent_id == d.id))
    return DepartmentOut(
        id=d.id,
        parent_id=d.parent_id,
        code=d.code,
        name=d.name,
        is_active=d.is_active,
        user_count=await _active_users(db, User.department_id, d.id),
        child_count=children or 0,
    )


async def _code_free(db: AsyncSession, code: str, department_id: uuid.UUID | None) -> None:
    query = select(Department.id).where(func.upper(Department.code) == code)
    if department_id:
        query = query.where(Department.id != department_id)
    if await db.scalar(query):
        raise _problem(409, "DEPARTMENT_CODE_TAKEN", "Mã phòng ban đã được dùng", "code")


async def _check_parent(
    db: AsyncSession, parent_id: uuid.UUID | None, department_id: uuid.UUID | None
) -> None:
    """The parent exists and is neither the department itself nor one below it."""
    if parent_id is None:
        return
    current: uuid.UUID | None = parent_id
    seen: set[uuid.UUID] = set()
    while current is not None:
        if current == department_id or current in seen:
            raise _problem(
                422, "DEPARTMENT_CYCLE", "Không thể đặt phòng ban dưới chính nó", "parentId"
            )
        seen.add(current)
        row = await db.get(Department, current)
        if row is None:
            raise _problem(422, "UNKNOWN_DEPARTMENT", "Phòng ban cha không tồn tại", "parentId")
        current = row.parent_id


def _snapshot(d: Department) -> dict[str, object]:
    return {
        "code": d.code,
        "name": d.name,
        "parentId": str(d.parent_id) if d.parent_id else None,
        "isActive": d.is_active,
    }


async def create_department(
    db: AsyncSession, actor_id: uuid.UUID, body: DepartmentCreate
) -> DepartmentOut:
    code = body.code.upper()
    await _code_free(db, code, None)
    await _check_parent(db, body.parent_id, None)
    d = Department(id=uuid7(), code=code, name=body.name, parent_id=body.parent_id)
    db.add(d)
    await db.flush()
    audit.record(db, actor_id, "department.create", "department", d.id, after=_snapshot(d))
    await db.commit()
    await db.refresh(d)
    return await _department_out(db, d)


async def update_department(
    db: AsyncSession, actor_id: uuid.UUID, department_id: uuid.UUID, body: DepartmentUpdate
) -> DepartmentOut:
    d = await db.scalar(select(Department).where(Department.id == department_id).with_for_update())
    if d is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy phòng ban")
    before = _snapshot(d)
    sent = body.model_fields_set
    if "code" in sent and body.code is not None:
        code = body.code.upper()
        await _code_free(db, code, d.id)
        d.code = code
    if "name" in sent and body.name is not None:
        d.name = body.name
    if "parent_id" in sent and body.parent_id != d.parent_id:
        await _check_parent(db, body.parent_id, d.id)
        d.parent_id = body.parent_id
    if "is_active" in sent and body.is_active is not None and body.is_active != d.is_active:
        if not body.is_active:
            users = await _active_users(db, User.department_id, d.id)
            children = await db.scalar(
                select(func.count()).where(Department.parent_id == d.id, Department.is_active)
            )
            if users or children:
                raise ProblemError(
                    409,
                    "DEPARTMENT_IN_USE",
                    "Phòng ban còn người dùng hoặc phòng ban con đang dùng",
                    extensions={"userCount": users, "childCount": children or 0},
                )
        d.is_active = body.is_active
    after = _snapshot(d)
    if after != before:
        d.updated_at = datetime.now(UTC)
        audit.record(
            db, actor_id, "department.update", "department", d.id, before=before, after=after
        )
    if after["parentId"] != before["parentId"]:
        # Everyone below now sits under other departments too (UC-15 7a).
        await db.flush()
        moved = (
            await db.scalars(select(User.id).where(User.department_id.in_(with_below(d.id))))
        ).all()
        await standing_assignments.apply_to(db, moved, actor_id)
    await db.commit()
    await db.refresh(d)
    return await _department_out(db, d)


# --- Job titles ----------------------------------------------------------------------------


async def _job_title_out(db: AsyncSession, j: JobTitle) -> JobTitleOut:
    return JobTitleOut(
        id=j.id,
        code=j.code,
        name=j.name,
        is_active=j.is_active,
        user_count=await _active_users(db, User.job_title_id, j.id),
    )


async def _title_code_free(db: AsyncSession, code: str, job_title_id: uuid.UUID | None) -> None:
    query = select(JobTitle.id).where(func.upper(JobTitle.code) == code)
    if job_title_id:
        query = query.where(JobTitle.id != job_title_id)
    if await db.scalar(query):
        raise _problem(409, "JOB_TITLE_CODE_TAKEN", "Mã chức danh đã được dùng", "code")


async def create_job_title(
    db: AsyncSession, actor_id: uuid.UUID, body: JobTitleCreate
) -> JobTitleOut:
    code = body.code.upper()
    await _title_code_free(db, code, None)
    j = JobTitle(id=uuid7(), code=code, name=body.name)
    db.add(j)
    await db.flush()
    audit.record(
        db, actor_id, "job_title.create", "job_title", j.id, after={"code": code, "name": j.name}
    )
    await db.commit()
    await db.refresh(j)
    return await _job_title_out(db, j)


async def update_job_title(
    db: AsyncSession, actor_id: uuid.UUID, job_title_id: uuid.UUID, body: JobTitleUpdate
) -> JobTitleOut:
    j = await db.scalar(select(JobTitle).where(JobTitle.id == job_title_id).with_for_update())
    if j is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy chức danh")
    before = {"code": j.code, "name": j.name, "isActive": j.is_active}
    sent = body.model_fields_set
    if "code" in sent and body.code is not None:
        code = body.code.upper()
        await _title_code_free(db, code, j.id)
        j.code = code
    if "name" in sent and body.name is not None:
        j.name = body.name
    if "is_active" in sent and body.is_active is not None and body.is_active != j.is_active:
        users = await _active_users(db, User.job_title_id, j.id)
        if not body.is_active and users:
            raise ProblemError(
                409,
                "JOB_TITLE_IN_USE",
                "Chức danh còn người dùng",
                extensions={"userCount": users},
            )
        j.is_active = body.is_active
    after = {"code": j.code, "name": j.name, "isActive": j.is_active}
    if after != before:
        j.updated_at = datetime.now(UTC)
        audit.record(
            db, actor_id, "job_title.update", "job_title", j.id, before=before, after=after
        )
    await db.commit()
    await db.refresh(j)
    return await _job_title_out(db, j)
