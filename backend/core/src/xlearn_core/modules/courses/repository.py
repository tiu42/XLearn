"""Data access for the Courses module (content.*, enrollments of the caller)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, and_, case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.course_queries import CourseSearch
from xlearn_core.common.db.models.content import (
    Category,
    Course,
    CourseDepartment,
    CourseLevel,
    CourseStatus,
    SelfEnrollScope,
)
from xlearn_core.common.db.models.core import Department, User
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus, EnrollmentType
from xlearn_core.common.pagination import Cursor, after


@dataclass(frozen=True)
class CatalogFilter:
    q: str | None = None
    category_id: uuid.UUID | None = None
    level: CourseLevel | None = None
    max_minutes: int | None = None


@dataclass(frozen=True)
class CatalogRow:
    course: Course
    enrollment: Enrollment | None
    cursor: Cursor


async def list_categories(db: AsyncSession) -> Sequence[Category]:
    return (await db.scalars(select(Category).order_by(Category.sort_order, Category.name))).all()


def _self_enrollable_by(user_id: uuid.UUID) -> ColumnElement[bool]:
    """Q-13: published, open to self-enrolment, and open to the user: the whole company,
    or a department that is the user's own or one above it."""
    own = (
        select(Department.id, Department.parent_id)
        .join(User, User.department_id == Department.id)
        .where(User.id == user_id)
        .cte("own_and_above", recursive=True)
    )
    # UNION, not UNION ALL: a cycle in the department tree must not loop forever.
    own_and_above = own.union(
        select(Department.id, Department.parent_id).join(own, Department.id == own.c.parent_id)
    )
    return and_(
        Course.status == CourseStatus.PUBLISHED,
        Course.self_enroll_enabled,
        or_(
            Course.self_enroll_scope == SelfEnrollScope.COMPANY,
            Course.id.in_(
                select(CourseDepartment.course_id).where(
                    CourseDepartment.department_id.in_(select(own_and_above.c.id))
                )
            ),
        ),
    )


async def list_catalog(
    db: AsyncSession,
    user_id: uuid.UUID,
    flt: CatalogFilter,
    *,
    cursor: Cursor | None,
    limit: int,
) -> tuple[list[CatalogRow], int]:
    """Up to ``limit`` rows after ``cursor`` and the number of rows on all pages."""
    conditions = [_self_enrollable_by(user_id)]
    if flt.category_id:
        # A parent category covers its children (4.7).
        conditions.append(
            Course.category_id.in_(
                select(Category.id).where(
                    or_(Category.id == flt.category_id, Category.parent_id == flt.category_id)
                )
            )
        )
    if flt.level:
        conditions.append(Course.level == flt.level)
    if flt.max_minutes:
        conditions.append(Course.estimated_minutes <= flt.max_minutes)

    # 4.8: title > tag > description; at equal rank the courses assigned to me come first.
    rank: ColumnElement[int] = literal(0)
    if flt.q:
        search = CourseSearch(flt.q)
        conditions.append(search.condition)
        rank = search.rank * 2 + case((Enrollment.type == EnrollmentType.ASSIGNED, 0), else_=1)
    at: ColumnElement[Any] = func.coalesce(Course.published_at, Course.created_at)

    total = await db.scalar(select(func.count()).select_from(Course).where(*conditions)) or 0

    query = (
        select(Course, Enrollment, rank.label("rank"), at.label("at"))
        .outerjoin(
            Enrollment,
            and_(
                Enrollment.course_id == Course.id,
                Enrollment.user_id == user_id,
                Enrollment.status != EnrollmentStatus.REMOVED,
            ),
        )
        .where(*conditions)
        # By label: ordering by the literal rank 0 would read as a column position.
        .order_by("rank", at.desc(), Course.id.desc())
        .limit(limit)
    )
    if cursor:
        query = query.where(after(cursor, rank, at, Course.__table__.c.id))
    rows = await db.execute(query)
    return [
        CatalogRow(course, enrollment, Cursor(int(r), a, course.id))
        for course, enrollment, r, a in rows
    ], total
