"""Data access for the Users module."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.core import Department, JobTitle, User, UserStatus
from xlearn_core.common.instructors import may_own, may_teach


async def list_departments(
    db: AsyncSession, *, include_inactive: bool
) -> Sequence[Row[Department, int, int]]:
    """Flat, by name; parent_id gives the tree. Each with its active users, not counting the
    departments below it."""
    users = (
        select(func.count())
        .where(User.department_id == Department.id, User.status == UserStatus.ACTIVE)
        .correlate(Department)
        .scalar_subquery()
    )
    below = aliased(Department)
    children = (
        select(func.count())
        .where(below.parent_id == Department.id)
        .correlate(Department)
        .scalar_subquery()
    )
    query = select(Department, users, children).order_by(Department.name, Department.id)
    if not include_inactive:
        query = query.where(Department.is_active)
    return (await db.execute(query)).all()


async def list_instructors(
    db: AsyncSession, q: str | None, *, limit: int
) -> Sequence[Row[User, str | None, bool]]:
    """People who may teach, by name, with their department and whether they may own a
    course (22/12/2026)."""
    query = (
        select(User, Department.name, may_own())
        .outerjoin(Department, Department.id == User.department_id)
        .where(may_teach())
        .order_by(User.full_name, User.id)
        .limit(limit)
    )
    if q:
        query = query.where(plain_search(q, User.full_name, User.email, User.employee_code))
    return (await db.execute(query)).all()


async def list_job_titles(
    db: AsyncSession, *, include_inactive: bool
) -> Sequence[Row[JobTitle, int]]:
    """By name, each with its active users."""
    users = (
        select(func.count())
        .where(User.job_title_id == JobTitle.id, User.status == UserStatus.ACTIVE)
        .correlate(JobTitle)
        .scalar_subquery()
    )
    query = select(JobTitle, users).order_by(JobTitle.name, JobTitle.id)
    if not include_inactive:
        query = query.where(JobTitle.is_active)
    return (await db.execute(query)).all()
