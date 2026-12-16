"""Data access for the Learning module (learning.enrollments, lesson_progress)."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, and_, case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.course_queries import CourseSearch, self_enrollable_by, visible_lesson
from xlearn_core.common.db.models.content import (
    Course,
    CourseStatus,
    Lesson,
    Module,
    Slide,
    SlideDeck,
    SlideDeckStatus,
)
from xlearn_core.common.db.models.learning import (
    Enrollment,
    EnrollmentStatus,
    EnrollmentType,
    LessonProgress,
    ProgressStatus,
)
from xlearn_core.common.due import due_rank
from xlearn_core.common.pagination import Cursor, after
from xlearn_shared.ids import uuid7


@dataclass(frozen=True)
class MyEnrollmentsFilter:
    q: str | None = None
    status: ProgressStatus | None = None
    type: EnrollmentType | None = None


@dataclass(frozen=True)
class MyEnrollmentRow:
    enrollment: Enrollment
    course: Course
    learning_status: ProgressStatus
    cursor: Cursor


def _learning_status() -> ColumnElement[str]:
    """Not started = active, 0 % and no lesson opened yet."""
    return case(
        (Enrollment.status == EnrollmentStatus.COMPLETED, ProgressStatus.COMPLETED.value),
        (
            and_(Enrollment.progress_pct == 0, Enrollment.last_lesson_id.is_(None)),
            ProgressStatus.NOT_STARTED.value,
        ),
        else_=ProgressStatus.IN_PROGRESS.value,
    )


async def list_my_enrollments(
    db: AsyncSession,
    user_id: uuid.UUID,
    flt: MyEnrollmentsFilter,
    *,
    today: date,
    cursor: Cursor | None,
    limit: int,
) -> tuple[list[MyEnrollmentRow], dict[ProgressStatus, int]]:
    """Up to ``limit`` rows after ``cursor``: overdue, due soon, then last studied. The
    counts per learning status ignore ``flt.status``, for the tabs."""
    conditions = [Enrollment.user_id == user_id, Enrollment.status != EnrollmentStatus.REMOVED]
    if flt.type:
        conditions.append(Enrollment.type == flt.type)
    if flt.q:
        conditions.append(CourseSearch(flt.q).condition)

    status = _learning_status().label("learning_status")
    grouped = (
        select(status)
        .select_from(Enrollment)
        .join(Course, Course.id == Enrollment.course_id)
        .where(*conditions)
        .subquery()
    )
    counts = {
        ProgressStatus(s): n
        for s, n in await db.execute(
            select(grouped.c.learning_status, func.count()).group_by(grouped.c.learning_status)
        )
    }

    rank = due_rank(today)
    at: ColumnElement[Any] = func.coalesce(Enrollment.last_accessed_at, Enrollment.enrolled_at)
    query = (
        select(Enrollment, Course, status, rank.label("rank"), at.label("at"))
        .join(Course, Course.id == Enrollment.course_id)
        .where(*conditions)
        .order_by("rank", at.desc(), Enrollment.id.desc())
        .limit(limit)
    )
    if flt.status:
        query = query.where(_learning_status() == flt.status.value)
    if cursor:
        query = query.where(after(cursor, rank, at, Enrollment.__table__.c.id))
    rows = await db.execute(query)
    return [
        MyEnrollmentRow(e, c, ProgressStatus(s), Cursor(r, a, e.id)) for e, c, s, r, a in rows
    ], counts


async def count_completed_lessons(
    db: AsyncSession, enrollment_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    if not enrollment_ids:
        return {}
    rows = await db.execute(
        select(LessonProgress.enrollment_id, func.count())
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .join(Module, Module.id == Lesson.module_id)
        .where(
            LessonProgress.enrollment_id.in_(enrollment_ids),
            LessonProgress.status == ProgressStatus.COMPLETED,
            visible_lesson(),
        )
        .group_by(LessonProgress.enrollment_id)
    )
    return {enrollment_id: count for enrollment_id, count in rows}


async def find_enrollment(
    db: AsyncSession, user_id: uuid.UUID, course_id: uuid.UUID
) -> Enrollment | None:
    """Removed ones included."""
    return (
        await db.scalars(
            select(Enrollment).where(
                Enrollment.user_id == user_id, Enrollment.course_id == course_id
            )
        )
    ).one_or_none()


async def self_enrollable(
    db: AsyncSession, user_id: uuid.UUID, course_id: uuid.UUID
) -> bool | None:
    """Q-13 for one course; None when there is no such published course."""
    return await db.scalar(
        select(self_enrollable_by(user_id)).where(
            Course.id == course_id, Course.status == CourseStatus.PUBLISHED
        )
    )


async def add_self_enrollment(db: AsyncSession, user_id: uuid.UUID, course_id: uuid.UUID) -> bool:
    """False when an enrollment appeared in the meantime (double click, an assignment)."""
    inserted = await db.scalar(
        insert(Enrollment)
        .values(id=uuid7(), user_id=user_id, course_id=course_id, type=EnrollmentType.SELF)
        .on_conflict_do_nothing(index_elements=[Enrollment.user_id, Enrollment.course_id])
        .returning(Enrollment.id)
    )
    return inserted is not None


async def lock_enrollments(
    db: AsyncSession, user_id: uuid.UUID, lesson_ids: Collection[uuid.UUID]
) -> None:
    """Makes writers of the same progress wait for each other. Always in id order, so two
    batches that touch the same courses cannot deadlock."""
    courses = select(Lesson.course_id).where(Lesson.id.in_(lesson_ids))
    await db.execute(
        select(Enrollment)
        .where(Enrollment.user_id == user_id, Enrollment.course_id.in_(courses))
        .order_by(Enrollment.id)
        .with_for_update()
    )


async def count_for_completion(db: AsyncSession, enrollment: Enrollment) -> tuple[int, int]:
    """(finished, total) lessons that count: the required ones, or all of them in a course
    where every lesson is optional."""
    done = func.count().filter(LessonProgress.status == ProgressStatus.COMPLETED)
    required = Lesson.is_required
    row = (
        await db.execute(
            select(done.filter(required), func.count().filter(required), done, func.count())
            .select_from(Lesson)
            .join(Module, Module.id == Lesson.module_id)
            .outerjoin(
                LessonProgress,
                and_(
                    LessonProgress.lesson_id == Lesson.id,
                    LessonProgress.user_id == enrollment.user_id,
                ),
            )
            .where(Lesson.course_id == enrollment.course_id, visible_lesson())
        )
    ).one()
    return (row[0], row[1]) if row[1] else (row[2], row[3])


async def count_slides(db: AsyncSession, lesson_id: uuid.UUID) -> int:
    """Of the deck learners see."""
    count = await db.scalar(
        select(func.count())
        .select_from(Slide)
        .join(SlideDeck, SlideDeck.id == Slide.deck_id)
        .where(SlideDeck.lesson_id == lesson_id, SlideDeck.status == SlideDeckStatus.ACCEPTED)
    )
    return count or 0
