"""The courses an instructor manages (UC-15). Shared by the Courses module (editing), the
Learning module (learners of a course) and the Lessons module (previewing)."""

from __future__ import annotations

import uuid

from sqlalchemy import ColumnElement, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import Course, CourseInstructor
from xlearn_shared.problem import ProblemError


def managed_by(user: CurrentUser) -> ColumnElement[bool]:
    """Courses the user may manage: the ones they teach, or all for an admin (2.1)."""
    if "ADMIN" in user.roles:
        return Course.deleted_at.is_(None)
    return and_(
        Course.deleted_at.is_(None),
        Course.id.in_(
            select(CourseInstructor.course_id).where(CourseInstructor.user_id == user.user_id)
        ),
    )


async def managed_course(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, *, lock: bool = False
) -> Course:
    """A course the user does not manage answers 404, like one that does not exist. ``lock``
    holds it until commit."""
    query = select(Course).where(Course.id == course_id, managed_by(user))
    if lock:
        # FOR UPDATE also holds back a learner joining at the same time (foreign key).
        query = query.with_for_update(of=Course)
    course: Course | None = await db.scalar(query)
    if course is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy khóa học")
    return course
