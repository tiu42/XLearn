"""Data access for the Courses module (content.*, enrollments of the caller)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, and_, case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.course_queries import CourseSearch, self_enrollable_by, visible_lesson
from xlearn_core.common.db.models.content import (
    Category,
    ContentStatus,
    Course,
    CourseInstructor,
    CourseLevel,
    Lesson,
    Module,
    QuizSlot,
)
from xlearn_core.common.db.models.core import Department, User
from xlearn_core.common.db.models.learning import (
    Enrollment,
    EnrollmentStatus,
    EnrollmentType,
    LessonProgress,
    ProgressStatus,
)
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


async def list_catalog(
    db: AsyncSession,
    user_id: uuid.UUID,
    flt: CatalogFilter,
    *,
    cursor: Cursor | None,
    limit: int,
) -> tuple[list[CatalogRow], int]:
    """Up to ``limit`` rows after ``cursor`` and the number of rows on all pages."""
    conditions = [self_enrollable_by(user_id)]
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


@dataclass(frozen=True)
class CourseAccess:
    course: Course
    enrollment: Enrollment | None
    self_enrollable: bool


async def find_course(db: AsyncSession, user_id: uuid.UUID, slug: str) -> CourseAccess | None:
    """The course with the caller's enrollment, removed ones included. Who may see it is
    decided in the service."""
    row = (
        await db.execute(
            select(Course, Enrollment, self_enrollable_by(user_id).label("self_enrollable"))
            .outerjoin(
                Enrollment, and_(Enrollment.course_id == Course.id, Enrollment.user_id == user_id)
            )
            .where(Course.slug == slug)
        )
    ).one_or_none()
    return CourseAccess(row[0], row[1], row[2]) if row else None


async def list_outline(
    db: AsyncSession, course_id: uuid.UUID, user_id: uuid.UUID, *, drafts: bool = False
) -> list[tuple[Module, Lesson, ProgressStatus | None]]:
    """Published lessons in course order, each with the caller's progress. ``drafts`` adds the
    ones not published yet, for who teaches the course."""
    not_archived = and_(
        Lesson.status != ContentStatus.ARCHIVED, Module.status != ContentStatus.ARCHIVED
    )
    rows = await db.execute(
        select(Module, Lesson, LessonProgress.status)
        .join(Lesson, Lesson.module_id == Module.id)
        .outerjoin(
            LessonProgress,
            and_(LessonProgress.lesson_id == Lesson.id, LessonProgress.user_id == user_id),
        )
        .where(Lesson.course_id == course_id, not_archived if drafts else visible_lesson())
        .order_by(Module.position, Lesson.position)
    )
    return [(module, lesson, status) for module, lesson, status in rows]


async def count_quiz_questions(db: AsyncSession, course_id: uuid.UUID) -> dict[uuid.UUID, int]:
    """Questions per quiz lesson of the course, as set up (one per slot)."""
    rows = await db.execute(
        select(QuizSlot.lesson_id, func.count())
        .join(Lesson, Lesson.id == QuizSlot.lesson_id)
        .where(Lesson.course_id == course_id)
        .group_by(QuizSlot.lesson_id)
    )
    return {lesson_id: count for lesson_id, count in rows}


async def list_instructors(
    db: AsyncSession, course_id: uuid.UUID
) -> list[tuple[User, str | None, bool]]:
    """With department names and whether they own the course, the owner first."""
    rows = await db.execute(
        select(User, Department.name, CourseInstructor.is_owner)
        .join(CourseInstructor, CourseInstructor.user_id == User.id)
        .outerjoin(Department, Department.id == User.department_id)
        .where(CourseInstructor.course_id == course_id)
        .order_by(CourseInstructor.is_owner.desc(), CourseInstructor.assigned_at, User.id)
    )
    return [(user, department, is_owner) for user, department, is_owner in rows]
