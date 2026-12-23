"""Department and group assignments of courses reach people who join later (UC-15 7a, UC-22 3b).

An assignment by department or user group stays active until replaced. Whenever something can
make a person newly reached (an account created, enabled, moved to another department or job
title, added to a group, a group's criteria or a department's parent changed), ``apply_to`` is
called in the same transaction with the people concerned. Per course the newest assignment
reaching them wins. Like assigning by hand: a new enrollment is ASSIGNED with the assignment's
due date, a SELF one becomes ASSIGNED and keeps its progress (7b), an ASSIGNED one is left
alone (7c); a REMOVED one is left alone too, as a move must not undo a removal (7f).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection
from datetime import date

from sqlalchemy import ColumnElement, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit
from xlearn_core.common.db.models.content import Course, CourseStatus
from xlearn_core.common.db.models.core import User, UserGroup, UserStatus
from xlearn_core.common.db.models.learning import (
    AssignmentTarget,
    CourseAssignment,
    Enrollment,
    EnrollmentStatus,
    EnrollmentType,
)
from xlearn_core.common.departments import with_below
from xlearn_core.common.notifications import notify_assigned
from xlearn_core.common.user_groups import member_ids
from xlearn_shared.ids import uuid7


async def _standing(db: AsyncSession) -> list[tuple[CourseAssignment, UserGroup | None]]:
    """Active department and group assignments of published courses, newest first."""
    rows = await db.execute(
        select(CourseAssignment, UserGroup)
        .join(Course, Course.id == CourseAssignment.course_id)
        .outerjoin(UserGroup, UserGroup.id == CourseAssignment.group_id)
        .where(
            CourseAssignment.is_active,
            CourseAssignment.target.in_([AssignmentTarget.DEPARTMENT, AssignmentTarget.GROUP]),
            Course.status == CourseStatus.PUBLISHED,
            Course.deleted_at.is_(None),
        )
        .order_by(CourseAssignment.created_at.desc(), CourseAssignment.id.desc())
    )
    return [(a, g) for a, g in rows]


def _reach(assignment: CourseAssignment, group: UserGroup | None) -> ColumnElement[bool] | None:
    if assignment.target == AssignmentTarget.GROUP:
        if group is None or group.deleted_at is not None:
            return None
        return User.id.in_(member_ids(group))
    if assignment.department_id is None:
        return None
    if assignment.include_sub_departments:
        return User.department_id.in_(with_below(assignment.department_id))
    return User.department_id == assignment.department_id


async def apply_to(db: AsyncSession, user_ids: Collection[uuid.UUID], actor_id: uuid.UUID) -> int:
    """Enrolls whoever of ``user_ids`` a standing assignment reaches now; returns how many
    enrollments were created or turned into ASSIGNED. Nothing is committed."""
    people = list(set(user_ids))
    if not people:
        return 0
    standing = await _standing(db)
    if not standing:
        return 0
    chosen: dict[tuple[uuid.UUID, uuid.UUID], CourseAssignment] = {}  # (user, course) → newest
    for assignment, group in standing:
        reach = _reach(assignment, group)
        if reach is None:
            continue
        reached = await db.scalars(
            select(User.id).where(User.id.in_(people), User.status == UserStatus.ACTIVE, reach)
        )
        for user_id in reached:
            chosen.setdefault((user_id, assignment.course_id), assignment)
    if not chosen:
        return 0
    courses = {course_id for _, course_id in chosen}
    existing = {
        (e.user_id, e.course_id): e
        for e in await db.scalars(
            select(Enrollment)
            .where(Enrollment.user_id.in_(people), Enrollment.course_id.in_(courses))
            .with_for_update()
        )
    }
    created: list[dict[str, object]] = []
    by_course: dict[uuid.UUID, dict[str, list[str]]] = defaultdict(
        lambda: {"created": [], "converted": []}
    )
    for (user_id, course_id), assignment in sorted(chosen.items(), key=lambda kv: str(kv[0])):
        enrollment = existing.get((user_id, course_id))
        if enrollment is None:
            created.append(
                {
                    "id": uuid7(),
                    "user_id": user_id,
                    "course_id": course_id,
                    "type": EnrollmentType.ASSIGNED,
                    "assignment_id": assignment.id,
                    "due_date": assignment.due_date,
                    "enrolled_by": assignment.assigned_by,
                }
            )
            by_course[course_id]["created"].append(str(user_id))
        elif (
            enrollment.type == EnrollmentType.SELF and enrollment.status != EnrollmentStatus.REMOVED
        ):
            enrollment.type = EnrollmentType.ASSIGNED
            enrollment.assignment_id = assignment.id
            enrollment.due_date = assignment.due_date
            enrollment.enrolled_by = assignment.assigned_by
            by_course[course_id]["converted"].append(str(user_id))
    if created:
        await db.execute(insert(Enrollment), created)
    for course_id, changes in by_course.items():
        audit.record(db, actor_id, "enrollment.auto_assign", "course", course_id, after=changes)
    told: dict[tuple[uuid.UUID, date | None], list[uuid.UUID]] = defaultdict(list)
    for (user_id, course_id), assignment in chosen.items():
        changes = by_course.get(course_id, {})
        if str(user_id) in (*changes.get("created", []), *changes.get("converted", [])):
            told[(course_id, assignment.due_date)].append(user_id)
    for (course_id, due), user_ids in told.items():
        course = await db.get(Course, course_id)
        if course is not None:
            await notify_assigned(db, user_ids, course, due)
    return sum(len(c["created"]) + len(c["converted"]) for c in by_course.values())
