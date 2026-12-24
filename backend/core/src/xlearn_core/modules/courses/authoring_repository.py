"""Data access for managing courses (UC-15)."""

from __future__ import annotations

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import ColumnElement, case, delete, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from xlearn_core.common.course_queries import CourseSearch, plain_search
from xlearn_core.common.db.models.bank import Question, QuestionStatus
from xlearn_core.common.db.models.content import (
    Category,
    ContentStatus,
    Course,
    CourseDepartment,
    CourseInstructor,
    CoursePublishRequest,
    CourseStatus,
    Lesson,
    Module,
    PublishRequestStatus,
)
from xlearn_core.common.db.models.core import Department, User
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
    # ALL: every course, for a training manager (22/12/2026); else those one teaches.
    scope: Literal["MINE", "ALL"] = "MINE"
    awaiting_approval: bool = False


def awaiting() -> ColumnElement[bool]:
    """A course with a request to publish waiting."""
    return Course.id.in_(
        select(CoursePublishRequest.course_id).where(
            CoursePublishRequest.status == PublishRequestStatus.PENDING
        )
    )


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


async def list_courses(
    db: AsyncSession,
    managed: ColumnElement[bool],
    flt: AuthoringFilter,
    *,
    cursor: Cursor | None,
    limit: int,
) -> tuple[list[AuthoringRow], dict[CourseStatus, int], int]:
    """Up to ``limit`` rows after ``cursor``, last changed first, the number of rows per status
    whatever the status filter, and the number awaiting approval whatever that filter."""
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
    waiting = await db.scalar(select(func.count()).where(*conditions, awaiting())) or 0
    if flt.awaiting_approval:
        conditions.append(awaiting())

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
    return (
        [
            AuthoringRow(course, category, Cursor(int(r), course.updated_at, course.id))
            for course, category, r in rows
        ],
        counts,
        waiting,
    )


async def my_roles(
    db: AsyncSession, user_id: uuid.UUID, course_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, bool]:
    """Of the courses the user teaches among these: whether they own it."""
    rows = await db.execute(
        select(CourseInstructor.course_id, CourseInstructor.is_owner).where(
            CourseInstructor.user_id == user_id, CourseInstructor.course_id.in_(course_ids)
        )
    )
    return {course_id: is_owner for course_id, is_owner in rows}


async def awaiting_ids(db: AsyncSession, course_ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    return set(await db.scalars(select(Course.id).where(Course.id.in_(course_ids), awaiting())))


async def latest_request(
    db: AsyncSession, course_id: uuid.UUID
) -> tuple[CoursePublishRequest, str, str | None] | None:
    """The latest request to publish, with the names of who asked and who decided."""
    decider = aliased(User)
    row = (
        await db.execute(
            select(CoursePublishRequest, User.full_name, decider.full_name)
            .join(User, User.id == CoursePublishRequest.requested_by)
            .outerjoin(decider, decider.id == CoursePublishRequest.decided_by)
            .where(CoursePublishRequest.course_id == course_id)
            .order_by(CoursePublishRequest.requested_at.desc(), CoursePublishRequest.id.desc())
            .limit(1)
        )
    ).first()
    return (row[0], row[1], row[2]) if row else None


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
    return {course_id: count for course_id, count in rows if course_id}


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


async def count_approved_questions(
    db: AsyncSession, course_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """What duplicating a course can copy of its question bank (UC-15 1b)."""
    rows = await db.execute(
        select(Question.course_id, func.count())
        .where(
            Question.course_id.in_(course_ids),
            Question.status == QuestionStatus.APPROVED,
            Question.current_version_id.is_not(None),
        )
        .group_by(Question.course_id)
    )
    return {course_id: count for course_id, count in rows if course_id}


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
    """By a course, or in a draft that would give it to one."""
    query = select(Course.id).where(
        or_(Course.code == code, Course.draft_info["code"].astext == code),
        Course.deleted_at.is_(None),
    )
    return await db.scalar(query.limit(1)) is not None


async def generated_codes(db: AsyncSession) -> set[str]:
    """Codes that look like the ones the system gives: K and digits."""
    in_draft = Course.draft_info["code"].astext
    return {
        code
        for column in (Course.code, in_draft)
        for code in await db.scalars(
            select(column).where(column.regexp_match("^K[0-9]+$"), Course.deleted_at.is_(None))
        )
    }
