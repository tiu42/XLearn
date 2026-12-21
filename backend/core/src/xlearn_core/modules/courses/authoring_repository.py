"""Data access for managing courses (UC-15)."""

from __future__ import annotations

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, and_, case, delete, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.course_queries import CourseSearch, plain_search
from xlearn_core.common.db.models.content import (
    Category,
    ContentStatus,
    Course,
    CourseDepartment,
    CourseInstructor,
    CourseStatus,
    Lesson,
    Module,
)
from xlearn_core.common.db.models.core import Department
from xlearn_core.common.db.models.exam import Exam, ExamAssignee, ExamStatus
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus, EnrollmentType
from xlearn_core.common.pagination import Cursor, after

# "XLCO": held until commit while a slug or a code is chosen, so two courses never get the
# same one.
_NAMES_LOCK = 0x584C434F


@dataclass(frozen=True)
class AuthoringFilter:
    q: str | None = None
    status: CourseStatus | None = None
    category_id: uuid.UUID | None = None


@dataclass(frozen=True)
class LearnerCounts:
    """Learners now in the course: studying or finished, not removed."""

    total: int = 0
    assigned: int = 0
    completed: int = 0

    @property
    def completed_pct(self) -> float | None:
        return round(100 * self.completed / self.total, 1) if self.total else None


@dataclass(frozen=True)
class AuthoringRow:
    course: Course
    category_name: str
    cursor: Cursor


def managed_by(user_id: uuid.UUID, *, is_admin: bool) -> ColumnElement[bool]:
    """Courses the user may manage: the ones they teach, or all for an admin (2.1)."""
    if is_admin:
        return Course.deleted_at.is_(None)
    return and_(
        Course.deleted_at.is_(None),
        Course.id.in_(
            select(CourseInstructor.course_id).where(CourseInstructor.user_id == user_id)
        ),
    )


async def list_courses(
    db: AsyncSession,
    managed: ColumnElement[bool],
    flt: AuthoringFilter,
    *,
    cursor: Cursor | None,
    limit: int,
) -> tuple[list[AuthoringRow], dict[CourseStatus, int]]:
    """Up to ``limit`` rows after ``cursor``, last changed first, and the number of rows per
    status whatever the status filter."""
    conditions = [managed]
    if flt.category_id:
        # A parent category covers its children (4.7).
        conditions.append(
            Course.category_id.in_(
                select(Category.id).where(
                    or_(Category.id == flt.category_id, Category.parent_id == flt.category_id)
                )
            )
        )
    rank: ColumnElement[int] = literal(0)
    if flt.q:
        search = CourseSearch(flt.q)
        by_code = plain_search(flt.q, Course.code)
        conditions.append(or_(by_code, search.condition))
        rank = case((by_code, 0), else_=search.rank)
    grouped = await db.execute(
        select(Course.status, func.count()).where(*conditions).group_by(Course.status)
    )
    counts = {status: count for status, count in grouped}

    at: ColumnElement[Any] = Course.__table__.c.updated_at
    query = (
        select(Course, Category.name, rank.label("rank"))
        .join(Category, Category.id == Course.category_id)
        .where(*conditions)
        # By label: ordering by the literal rank 0 would read as a column position.
        .order_by("rank", at.desc(), Course.id.desc())
        .limit(limit)
    )
    if flt.status:
        query = query.where(Course.status == flt.status)
    if cursor:
        query = query.where(after(cursor, rank, at, Course.__table__.c.id))
    rows = await db.execute(query)
    return [
        AuthoringRow(course, category, Cursor(int(r), course.updated_at, course.id))
        for course, category, r in rows
    ], counts


async def count_lessons(
    db: AsyncSession, course_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Lessons per course as its instructor sees them, drafts included."""
    rows = await db.execute(
        select(Lesson.course_id, func.count())
        .join(Module, Module.id == Lesson.module_id)
        .where(
            Lesson.course_id.in_(course_ids),
            Lesson.status != ContentStatus.ARCHIVED,
            Module.status != ContentStatus.ARCHIVED,
        )
        .group_by(Lesson.course_id)
    )
    return {course_id: count for course_id, count in rows}


async def count_learners(
    db: AsyncSession, course_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, LearnerCounts]:
    rows = await db.execute(
        select(
            Enrollment.course_id,
            func.count(),
            func.count().filter(Enrollment.type == EnrollmentType.ASSIGNED),
            func.count().filter(Enrollment.status == EnrollmentStatus.COMPLETED),
        )
        .where(Enrollment.course_id.in_(course_ids), Enrollment.status != EnrollmentStatus.REMOVED)
        .group_by(Enrollment.course_id)
    )
    return {
        course_id: LearnerCounts(total, assigned, completed)
        for course_id, total, assigned, completed in rows
    }


async def list_managed_states(
    db: AsyncSession, managed: ColumnElement[bool]
) -> list[tuple[uuid.UUID, CourseStatus, bool]]:
    """Id, status and has_unpublished_changes of every course the user manages."""
    rows = await db.execute(
        select(Course.id, Course.status, Course.has_unpublished_changes).where(managed)
    )
    return [(id_, status, changes) for id_, status, changes in rows]


async def count_active(db: AsyncSession, course_ids: Collection[uuid.UUID]) -> tuple[int, int]:
    """Enrollments still being studied: all of them, and the assigned ones."""
    row = (
        await db.execute(
            select(
                func.count(), func.count().filter(Enrollment.type == EnrollmentType.ASSIGNED)
            ).where(
                Enrollment.course_id.in_(course_ids), Enrollment.status == EnrollmentStatus.ACTIVE
            )
        )
    ).one()
    return row[0], row[1]


async def get_course(
    db: AsyncSession, managed: ColumnElement[bool], course_id: uuid.UUID, *, lock: bool = False
) -> Course | None:
    query = select(Course).where(Course.id == course_id, managed)
    if lock:
        # FOR UPDATE also holds back a learner joining at the same time (foreign key).
        query = query.with_for_update(of=Course)
    return await db.scalar(query)


async def list_department_ids(db: AsyncSession, course_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        await db.scalars(
            select(CourseDepartment.department_id)
            .where(CourseDepartment.course_id == course_id)
            .order_by(CourseDepartment.department_id)
        )
    )


async def set_departments(
    db: AsyncSession, course_id: uuid.UUID, department_ids: Collection[uuid.UUID]
) -> None:
    current = set(await list_department_ids(db, course_id))
    wanted = set(department_ids)
    if gone := current - wanted:
        await db.execute(
            delete(CourseDepartment).where(
                CourseDepartment.course_id == course_id, CourseDepartment.department_id.in_(gone)
            )
        )
    for department_id in wanted - current:
        db.add(CourseDepartment(course_id=course_id, department_id=department_id))


async def count_departments(db: AsyncSession, ids: Collection[uuid.UUID]) -> int:
    count = select(func.count()).select_from(Department).where(Department.id.in_(ids))
    return await db.scalar(count) or 0


async def category_exists(db: AsyncSession, category_id: uuid.UUID) -> bool:
    return await db.get(Category, category_id) is not None


async def list_exams(db: AsyncSession, course_id: uuid.UUID) -> Sequence[Exam]:
    """Exams of the course that can be its final exam."""
    return (
        await db.scalars(
            select(Exam)
            .where(Exam.course_id == course_id, Exam.status != ExamStatus.ARCHIVED)
            .order_by(Exam.created_at, Exam.id)
        )
    ).all()


async def is_used(db: AsyncSession, course_id: uuid.UUID) -> bool:
    """Someone joined it, even if removed since, or an exam belongs to it or is given to its
    learners: it can only be archived (UC-15 6c)."""
    enrolled = select(Enrollment.id).where(Enrollment.course_id == course_id).exists()
    has_exam = select(Exam.id).where(Exam.course_id == course_id).exists()
    assigned = select(ExamAssignee.id).where(ExamAssignee.course_id == course_id).exists()
    return bool(await db.scalar(select(or_(enrolled, has_exam, assigned))))


async def lock_names(db: AsyncSession) -> None:
    await db.execute(select(func.pg_advisory_xact_lock(_NAMES_LOCK)))


async def slugs_like(db: AsyncSession, base: str) -> set[str]:
    """Every slug ``base`` or ``base-…``, deleted courses included: an old link never opens
    another course."""
    return set(
        await db.scalars(
            select(Course.slug).where(
                or_(Course.slug == base, Course.slug.startswith(f"{base}-", autoescape=True))
            )
        )
    )


async def code_taken(db: AsyncSession, code: str) -> bool:
    query = select(Course.id).where(Course.code == code, Course.deleted_at.is_(None))
    return await db.scalar(query.limit(1)) is not None


async def generated_codes(db: AsyncSession) -> set[str]:
    """Codes that look like the ones the system gives: K and digits."""
    return set(
        await db.scalars(
            select(Course.code).where(
                Course.code.regexp_match("^K[0-9]+$"), Course.deleted_at.is_(None)
            )
        )
    )
