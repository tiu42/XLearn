"""My courses (UC-02 step 1)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.course_queries import count_lessons, instructor_names
from xlearn_core.common.db.models.learning import ProgressStatus
from xlearn_core.common.due import due_state, today_in_vietnam
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.modules.learning import repository
from xlearn_core.modules.learning.repository import MyEnrollmentsFilter
from xlearn_core.modules.learning.schemas import (
    EnrollmentRow,
    LearningStatusCounts,
    MyEnrollmentsPage,
)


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
    total = sum(counts.values())
    return MyEnrollmentsPage(
        items=[
            EnrollmentRow(
                id=r.enrollment.id,
                course_id=r.course.id,
                course_slug=r.course.slug,
                course_title=r.course.title,
                cover_url=None,  # until the Media module can sign URLs (UC-15)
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
