"""Lesson progress and what finishing a lesson does to the course (UC-05, UC-06, UC-08).
Shared by the Learning module (learning events) and the Quizzes module (quiz attempts)."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import certificates
from xlearn_core.common.course_queries import visible_lesson
from xlearn_core.common.db.models.content import (
    CompletionRule,
    Course,
    CourseStatus,
    Lesson,
    Module,
)
from xlearn_core.common.db.models.learning import (
    Enrollment,
    EnrollmentStatus,
    LessonProgress,
    ProgressStatus,
)
from xlearn_core.common.lesson_access import OpenLesson


async def lock_enrollments(
    db: AsyncSession, user_id: uuid.UUID, lesson_ids: Collection[uuid.UUID]
) -> None:
    """Makes writers of the same progress wait for each other. Always in id order, so two
    batches that touch the same courses cannot deadlock. Take it before any other row lock."""
    courses = select(Lesson.course_id).where(Lesson.id.in_(lesson_ids))
    await db.execute(
        select(Enrollment)
        .where(Enrollment.user_id == user_id, Enrollment.course_id.in_(courses))
        .order_by(Enrollment.id)
        .with_for_update()
    )


async def touch(db: AsyncSession, opened: OpenLesson, now: datetime) -> LessonProgress:
    """The caller's progress in the lesson, started if it was not, and the lesson made the
    one to resume. Safe to call more than once in a request."""
    enrollment = opened.enrollment
    progress = opened.progress or await db.get(
        LessonProgress, (enrollment.user_id, opened.lesson.id)
    )
    if progress is None:
        progress = LessonProgress(
            user_id=enrollment.user_id,
            lesson_id=opened.lesson.id,
            enrollment_id=enrollment.id,
            status=ProgressStatus.IN_PROGRESS,
        )
        db.add(progress)
        await db.flush()
    elif progress.status == ProgressStatus.NOT_STARTED:
        progress.status = ProgressStatus.IN_PROGRESS
    enrollment.last_lesson_id = opened.lesson.id
    enrollment.last_accessed_at = now
    return progress


async def complete(
    db: AsyncSession, opened: OpenLesson, progress: LessonProgress, now: datetime
) -> None:
    """Marks the lesson finished; it stays finished. Then the course may be."""
    if progress.status == ProgressStatus.COMPLETED:
        return
    progress.status = ProgressStatus.COMPLETED
    progress.completed_at = now
    await db.flush()
    await _update_course_progress(db, opened, now)


async def count_for_completion(db: AsyncSession, enrollment: Enrollment) -> tuple[int, int]:
    """(finished, total) lessons that count: the required ones, or all of them in a course
    where every lesson is optional."""
    lessons = await _counted_lessons(db, enrollment.course_id)
    done = await db.scalar(_count_done(lessons).where(LessonProgress.user_id == enrollment.user_id))
    return done or 0, len(lessons)


async def _counted_lessons(db: AsyncSession, course_id: uuid.UUID) -> list[uuid.UUID]:
    rows = (
        await db.execute(
            select(Lesson.id, Lesson.is_required)
            .join(Module, Module.id == Lesson.module_id)
            .where(Lesson.course_id == course_id, visible_lesson())
        )
    ).all()
    return [id_ for id_, required in rows if required] or [id_ for id_, _ in rows]


def _count_done(lessons: Collection[uuid.UUID]) -> Select[int]:
    return select(func.count()).where(
        LessonProgress.lesson_id.in_(lessons), LessonProgress.status == ProgressStatus.COMPLETED
    )


async def _update_course_progress(db: AsyncSession, opened: OpenLesson, now: datetime) -> None:
    """A finished course stays finished, whatever is added to it later; finishing it gives
    the certificate the course grants, if any (UC-13)."""
    enrollment = opened.enrollment
    if enrollment.status == EnrollmentStatus.COMPLETED:
        return
    done, total = await count_for_completion(db, enrollment)
    await _set_course_progress(db, enrollment, opened.course, done, total, now)


async def recount_course(db: AsyncSession, course: Course, now: datetime) -> None:
    """After the lessons that count have changed (UC-16): progress is otherwise only worked out
    when a lesson is finished, so whoever had done all the others would never reach 100 %.
    Finished courses stay finished."""
    if course.status == CourseStatus.DRAFT:
        return
    await db.flush()
    enrollments = (
        await db.scalars(
            select(Enrollment)
            .where(Enrollment.course_id == course.id, Enrollment.status == EnrollmentStatus.ACTIVE)
            .order_by(Enrollment.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).all()
    lessons = await _counted_lessons(db, course.id)
    if not lessons:
        return
    counts = await db.execute(
        _count_done(lessons).add_columns(LessonProgress.user_id).group_by(LessonProgress.user_id)
    )
    done = {user_id: count for count, user_id in counts}
    for enrollment in enrollments:
        await _set_course_progress(
            db, enrollment, course, done.get(enrollment.user_id, 0), len(lessons), now
        )


async def _set_course_progress(
    db: AsyncSession, enrollment: Enrollment, course: Course, done: int, total: int, now: datetime
) -> None:
    enrollment.progress_pct = round(Decimal(100 * done) / total, 2)
    if done == total and course.completion_rule == CompletionRule.ALL_LESSONS:
        enrollment.status = EnrollmentStatus.COMPLETED
        enrollment.completed_at = now
        await certificates.issue_for_course(db, enrollment.user_id, course, now)
