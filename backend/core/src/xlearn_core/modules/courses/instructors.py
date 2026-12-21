"""Changing who teaches a course (UC-15)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import CourseInstructor
from xlearn_core.common.db.models.core import User
from xlearn_core.common.instructors import may_teach
from xlearn_core.common.managed_courses import managed_course
from xlearn_core.modules.courses.authoring import check_version, save, view_of
from xlearn_core.modules.courses.authoring_schemas import AuthoringCourse, InstructorsInput
from xlearn_shared.problem import FieldError, ProblemError


async def set_instructors(
    db: AsyncSession,
    user: CurrentUser,
    course_id: uuid.UUID,
    data: InstructorsInput,
    if_match: str,
) -> AuthoringCourse:
    """Only the owner or an admin. Whoever is added, or made the owner, must be able to teach
    today; a disabled account already there may stay."""
    course = await managed_course(db, user, course_id, lock=True)
    current = {
        row.user_id: row
        for row in await db.scalars(
            select(CourseInstructor).where(CourseInstructor.course_id == course_id)
        )
    }
    own = current.get(user.user_id)
    if "ADMIN" not in user.roles and not (own and own.is_owner):
        raise ProblemError(
            403, "NOT_COURSE_OWNER", "Chỉ người phụ trách chính đổi được giảng viên của khóa"
        )
    check_version(course, if_match)

    wanted = {i.user_id: i.is_owner for i in data.instructors}
    before = {id_: row.is_owner for id_, row in current.items()}
    if wanted == before:
        return await view_of(db, user, course)
    to_check = {
        id_ for id_, is_owner in wanted.items() if id_ not in before or is_owner > before[id_]
    }
    able = set(await db.scalars(select(User.id).where(User.id.in_(to_check), may_teach())))
    if able != to_check:
        raise ProblemError(
            400,
            "VALIDATION_FAILED",
            "Dữ liệu không hợp lệ",
            errors=[FieldError(field="instructors", code="NOT_INSTRUCTOR")],
        )

    if gone := before.keys() - wanted.keys():
        await db.execute(
            delete(CourseInstructor).where(
                CourseInstructor.course_id == course_id, CourseInstructor.user_id.in_(gone)
            )
        )
    for id_, is_owner in wanted.items():
        if row := current.get(id_):
            row.is_owner = is_owner
        else:
            db.add(
                CourseInstructor(
                    course_id=course_id, user_id=id_, is_owner=is_owner, assigned_by=user.user_id
                )
            )
    audit.record(
        db,
        user.user_id,
        "course.instructors",
        "course",
        course_id,
        before=_logged(before),
        after=_logged(wanted),
    )
    return await save(db, user, course)


def _logged(instructors: dict[uuid.UUID, bool]) -> dict[str, Any]:
    return {
        "ownerId": next((str(id_) for id_, owner in instructors.items() if owner), None),
        "instructorIds": sorted(str(id_) for id_ in instructors),
    }
