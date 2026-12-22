"""Reminds learners of an assigned course before its due date (backlog section 4; 7.x
notifications type course.due_soon): once when 7 days or fewer are left, once more on the last
day. A dedupe key per enrollment, due date and step makes a round that runs twice send once,
and a new due date reminds again."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from xlearn_core.common.db.models.content import Course, CourseStatus
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus, EnrollmentType
from xlearn_core.common.notifications import NotificationType, notify

STEPS = (7, 1)  # days left, the largest first


async def run(sessions: async_sessionmaker[AsyncSession], today: date) -> int:
    """One round: how many reminders were written. ``today`` is the Vietnam calendar day."""
    async with sessions() as db:
        rows = (
            await db.execute(
                select(Enrollment.id, Enrollment.user_id, Enrollment.due_date, Course)
                .join(Course, Course.id == Enrollment.course_id)
                .where(
                    Enrollment.type == EnrollmentType.ASSIGNED,
                    Enrollment.status == EnrollmentStatus.ACTIVE,
                    Enrollment.due_date >= today,
                    Enrollment.due_date <= today + timedelta(days=STEPS[0]),
                    Course.status == CourseStatus.PUBLISHED,
                )
            )
        ).all()
        sent = 0
        for enrollment_id, user_id, due, course in rows:
            assert due is not None  # filtered by the query
            sent += await _remind(db, enrollment_id, user_id, due, course, today)
        await db.commit()
        return sent


async def _remind(
    db: AsyncSession,
    enrollment_id: uuid.UUID,
    user_id: uuid.UUID,
    due: date,
    course: Course,
    today: date,
) -> int:
    left = (due - today).days
    step = min(s for s in STEPS if left <= s)
    when = "hôm nay là hạn cuối" if left == 0 else f"còn {left} ngày đến hạn"
    return await notify(
        db,
        [user_id],
        NotificationType.COURSE_DUE_SOON,
        f"Khóa được chỉ định “{course.title}” {when}",
        body=f"Hạn hoàn thành: {due.strftime('%d/%m/%Y')}. Hoàn thành khóa học trước hạn nhé.",
        link=f"/courses/{course.slug}",
        dedupe_key=f"due:{enrollment_id}:{due.isoformat()}:{step}",
    )
