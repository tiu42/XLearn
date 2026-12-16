"""Who may open a lesson (UC-05, UC-06). Shared by the Courses, Lessons and Learning modules."""

from __future__ import annotations

import uuid
from collections.abc import Container
from dataclasses import dataclass

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from xlearn_core.common.course_queries import self_enrollable_by, visible_lesson
from xlearn_core.common.db.models.content import (
    ContentStatus,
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
from xlearn_shared.problem import ProblemError


def is_locked(
    lesson_id: uuid.UUID, prerequisite_id: uuid.UUID | None, completed: Container[uuid.UUID]
) -> bool:
    """UC-03 3b. Pass None for a prerequisite learners can no longer open: it must not
    block them for good. A finished lesson stays open."""
    return (
        prerequisite_id is not None
        and prerequisite_id not in completed
        and lesson_id not in completed
    )


@dataclass(frozen=True)
class OpenLesson:
    lesson: Lesson
    course: Course
    enrollment: Enrollment
    progress: LessonProgress | None


async def open_lesson(db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID) -> OpenLesson:
    """The lesson with the caller's enrollment and progress, or the problem that keeps them
    out. A course they may not see answers 404, as on its page (UC-03)."""
    needed, needed_module = aliased(Lesson), aliased(Module)
    visible_needed = (
        select(needed.id)
        .join(needed_module, needed_module.id == needed.module_id)
        .where(
            needed.status == ContentStatus.PUBLISHED,
            needed_module.status == ContentStatus.PUBLISHED,
        )
        .subquery()
    )
    needed_progress = aliased(LessonProgress)
    row = (
        await db.execute(
            select(
                Lesson,
                Course,
                Enrollment,
                LessonProgress,
                visible_needed.c.id,
                needed_progress.status,
                self_enrollable_by(user_id),
            )
            .join(Module, Module.id == Lesson.module_id)
            .join(Course, Course.id == Lesson.course_id)
            .outerjoin(
                Enrollment, and_(Enrollment.course_id == Course.id, Enrollment.user_id == user_id)
            )
            .outerjoin(
                LessonProgress,
                and_(LessonProgress.lesson_id == Lesson.id, LessonProgress.user_id == user_id),
            )
            .outerjoin(visible_needed, visible_needed.c.id == Lesson.prerequisite_lesson_id)
            .outerjoin(
                needed_progress,
                and_(
                    needed_progress.lesson_id == visible_needed.c.id,
                    needed_progress.user_id == user_id,
                ),
            )
            .where(Lesson.id == lesson_id, visible_lesson(), Course.status != CourseStatus.DRAFT)
        )
    ).one_or_none()

    not_found = ProblemError(404, "NOT_FOUND", "Không tìm thấy bài học")
    if row is None:
        raise not_found
    lesson, course, enrollment, progress, needed_id, needed_status, self_enrollable = row
    if enrollment is None:
        if not self_enrollable:
            raise not_found
        raise ProblemError(403, "NOT_ENROLLED", "Bạn chưa tham gia khóa học này")
    if enrollment.status == EnrollmentStatus.REMOVED:
        if course.status != CourseStatus.PUBLISHED:
            raise not_found
        raise ProblemError(403, "ENROLLMENT_REMOVED", "Bạn đã bị gỡ khỏi khóa học này")

    completed = set()
    if progress and progress.status == ProgressStatus.COMPLETED:
        completed.add(lesson.id)
    if needed_status == ProgressStatus.COMPLETED:
        completed.add(needed_id)
    if is_locked(lesson.id, needed_id, completed):
        raise ProblemError(403, "PREREQUISITE_REQUIRED", "Bạn cần học xong bài điều kiện trước")
    return OpenLesson(lesson, course, enrollment, progress)
