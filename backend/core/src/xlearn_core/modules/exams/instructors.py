"""Who writes the paper of an exam without a course and grades it (22/12/2026). An exam of a
course follows the course's instructors, changed on the course."""

from __future__ import annotations

import uuid
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, teaching_notices
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.core import User
from xlearn_core.common.db.models.exam import ExamInstructor
from xlearn_core.common.instructors import InstructorsInput, may_own, may_teach
from xlearn_core.modules.exams.authoring import check_version, commit, managed, save
from xlearn_core.modules.exams.authoring_schemas import AuthoringExam
from xlearn_shared.problem import FieldError, ProblemError


def _invalid(code: str) -> ProblemError:
    return ProblemError(
        400,
        "VALIDATION_FAILED",
        "Dữ liệu không hợp lệ",
        errors=[FieldError(field="instructors", code=code)],
    )


async def set_instructors(
    db: AsyncSession,
    redis: Redis,
    user: CurrentUser,
    exam_id: uuid.UUID,
    data: InstructorsInput,
    if_match: str,
) -> AuthoringExam:
    """The owner or an admin. As for a course: whoever is added must be able to teach today,
    whoever is made the owner must be a training manager or an admin."""
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    if exam.course_id:
        raise ProblemError(
            409, "EXAM_HAS_COURSE", "Người đào tạo của kỳ thi này được đổi ở khóa học"
        )
    check_version(exam, if_match)
    current = {
        row.user_id: row
        for row in await db.scalars(select(ExamInstructor).where(ExamInstructor.exam_id == exam.id))
    }
    wanted = {i.user_id: i.is_owner for i in data.instructors}
    before = {id_: row.is_owner for id_, row in current.items()}
    if wanted == before:
        return await save(db, user, exam)
    to_check = {
        id_ for id_, is_owner in wanted.items() if id_ not in before or is_owner > before[id_]
    }
    able = set(await db.scalars(select(User.id).where(User.id.in_(to_check), may_teach())))
    if able != to_check:
        raise _invalid("NOT_INSTRUCTOR")
    owner = next(id_ for id_, is_owner in wanted.items() if is_owner)
    if not before.get(owner) and not await db.scalar(
        select(exists().where(User.id == owner, may_own()))
    ):
        raise _invalid("NOT_TRAINING_MANAGER")

    # The owner moves first: one owner at most per exam (uq_exam_instructors_owner).
    for row in current.values():
        row.is_owner = False
    await db.flush()
    if gone := before.keys() - wanted.keys():
        await db.execute(
            delete(ExamInstructor).where(
                ExamInstructor.exam_id == exam.id, ExamInstructor.user_id.in_(gone)
            )
        )
    for id_, is_owner in wanted.items():
        if kept := current.get(id_):
            kept.is_owner = is_owner
        else:
            db.add(
                ExamInstructor(
                    exam_id=exam.id, user_id=id_, is_owner=is_owner, assigned_by=user.user_id
                )
            )
    audit.record(
        db,
        user.user_id,
        "exam.instructors",
        "exam",
        exam.id,
        before=_logged(before),
        after=_logged(wanted),
    )
    await teaching_notices.exam_instructors_changed(db, user, exam, before, wanted)
    await db.flush()
    return await commit(db, redis, await save(db, user, exam))


def _logged(instructors: dict[uuid.UUID, bool]) -> dict[str, Any]:
    return {
        "ownerId": next((str(id_) for id_, owner in instructors.items() if owner), None),
        "instructorIds": sorted(str(id_) for id_ in instructors),
    }
