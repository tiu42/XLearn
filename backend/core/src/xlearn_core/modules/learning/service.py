"""My courses (UC-02 step 1) and joining a course (UC-04)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.course_covers import cover_urls
from xlearn_core.common.course_queries import count_lessons, instructor_names
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus, ProgressStatus
from xlearn_core.common.due import due_state, today_in_vietnam
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.modules.learning import repository
from xlearn_core.modules.learning.repository import MyEnrollmentsFilter
from xlearn_core.modules.learning.schemas import (
    EnrollmentOut,
    EnrollmentRow,
    LearningStatusCounts,
    MyEnrollmentsPage,
)
from xlearn_shared.problem import ProblemError


async def list_my_enrollments(
    db: AsyncSession,
    user_id: uuid.UUID,
    flt: MyEnrollmentsFilter,
    *,
    cursor: str | None,
    limit: int,
) -> MyEnrollmentsPage:
    today = today_in_vietnam()
    rows, counts = await repository.list_my_enrollments(
        db,
        user_id,
        flt,
        today=today,
        cursor=Cursor.decode(cursor) if cursor else None,
        limit=limit + 1,  # one extra row tells whether there is a next page
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    course_ids = [r.course.id for r in rows]
    lessons = await count_lessons(db, course_ids)
    instructors = await instructor_names(db, course_ids)
    completed = await repository.count_completed_lessons(db, [r.enrollment.id for r in rows])
    covers = await cover_urls(db, [r.course for r in rows])
    total = sum(counts.values())
    return MyEnrollmentsPage(
        items=[
            EnrollmentRow(
                id=r.enrollment.id,
                course_id=r.course.id,
                course_slug=r.course.slug,
                course_title=r.course.title,
                cover_url=covers.get(r.course.id),
                level=r.course.level,
                instructor_names=instructors.get(r.course.id, []),
                type=r.enrollment.type,
                status=r.enrollment.status,
                learning_status=r.learning_status,
                due_date=r.enrollment.due_date,
                due_state=due_state(r.enrollment, today),
                progress_pct=float(r.enrollment.progress_pct),
                lesson_count=lessons.get(r.course.id, 0),
                completed_lesson_count=completed.get(r.enrollment.id, 0),
                last_lesson_id=r.enrollment.last_lesson_id,
                enrolled_at=r.enrollment.enrolled_at,
                completed_at=r.enrollment.completed_at,
            )
            for r in rows
        ],
        page=PageInfo(
            next_cursor=rows[-1].cursor.encode() if has_more else None, has_more=has_more
        ),
        total_count=counts.get(flt.status, 0) if flt.status else total,
        counts=LearningStatusCounts(
            all=total,
            not_started=counts.get(ProgressStatus.NOT_STARTED, 0),
            in_progress=counts.get(ProgressStatus.IN_PROGRESS, 0),
            completed=counts.get(ProgressStatus.COMPLETED, 0),
        ),
    )


def _existing(enrollment: Enrollment) -> EnrollmentOut:
    """UC-04 1a: only an instructor can put a removed learner back."""
    if enrollment.status == EnrollmentStatus.REMOVED:
        raise ProblemError(403, "ENROLLMENT_REMOVED", "Bạn đã bị gỡ khỏi khóa học này")
    return EnrollmentOut(
        id=enrollment.id,
        course_id=enrollment.course_id,
        type=enrollment.type,
        status=enrollment.status,
        due_date=enrollment.due_date,
        progress_pct=float(enrollment.progress_pct),
        last_lesson_id=enrollment.last_lesson_id,
        enrolled_at=enrollment.enrolled_at,
        completed_at=enrollment.completed_at,
    )


async def enroll(
    db: AsyncSession, user_id: uuid.UUID, course_id: uuid.UUID
) -> tuple[EnrollmentOut, bool]:
    """The caller's enrollment and whether this call created it."""
    enrollment = await repository.find_enrollment(db, user_id, course_id)
    if enrollment:
        return _existing(enrollment), False

    allowed = await repository.self_enrollable(db, user_id, course_id)
    if allowed is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy khóa học")
    if not allowed:
        raise ProblemError(403, "SELF_ENROLL_NOT_ALLOWED", "Bạn không thể tự tham gia khóa học này")

    created = await repository.add_self_enrollment(db, user_id, course_id)
    await db.commit()
    enrollment = await repository.find_enrollment(db, user_id, course_id)
    assert enrollment is not None
    return _existing(enrollment), created
