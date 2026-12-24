"""The learners of a course, for who teaches it (UC-15 step 7): the list, assigning people and
departments, due dates, removing. Notifications come with their own feature (21/12/2026)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, xlsx
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import Course, CourseStatus
from xlearn_core.common.db.models.core import Department, User, UserGroup, UserStatus
from xlearn_core.common.db.models.learning import (
    AssignmentTarget,
    CourseAssignment,
    Enrollment,
    EnrollmentStatus,
    EnrollmentType,
)
from xlearn_core.common.due import DueState, due_state, today_in_vietnam
from xlearn_core.common.learner_states import is_untouched
from xlearn_core.common.managed_courses import managed_course, owned_course
from xlearn_core.common.notifications import notify_assigned
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.common.user_groups import member_ids
from xlearn_core.modules.learning import learner_repository as repository
from xlearn_core.modules.learning.learner_repository import LearnersFilter
from xlearn_core.modules.learning.learner_schemas import (
    AssignableUser,
    AssignLearnersInput,
    AssignLearnersResult,
    CourseLearner,
    CourseLearnersPage,
    LearnerState,
    SkippedUser,
    SkipReason,
)
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError


def _invalid(field_name: str, code: str) -> ProblemError:
    return ProblemError(
        400,
        "VALIDATION_FAILED",
        "Dữ liệu không hợp lệ",
        errors=[FieldError(field=field_name, code=code)],
    )


def _check_due_date(due_date: date | None) -> None:
    if due_date and due_date < today_in_vietnam():
        raise _invalid("dueDate", "IN_THE_PAST")


# ---------- Reading


def _learner(
    enrollment: Enrollment, user: User, department_name: str | None, today: date
) -> CourseLearner:
    return CourseLearner(
        enrollment_id=enrollment.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        department_name=department_name,
        type=enrollment.type,
        status=enrollment.status,
        progress_pct=float(enrollment.progress_pct),
        due_date=enrollment.due_date,
        due_state=due_state(enrollment, today),
        not_started=enrollment.status == EnrollmentStatus.ACTIVE and is_untouched(enrollment),
        enrolled_at=enrollment.enrolled_at,
        completed_at=enrollment.completed_at,
        removed_at=enrollment.removed_at,
        removed_reason=enrollment.removed_reason,
    )


async def list_learners(
    db: AsyncSession,
    user: CurrentUser,
    course_id: uuid.UUID,
    flt: LearnersFilter,
    *,
    cursor: str | None,
    limit: int,
) -> CourseLearnersPage:
    await managed_course(db, user, course_id)
    today = today_in_vietnam()
    conditions = repository.conditions_of(course_id, flt)
    rows = await repository.list_learners(
        db,
        conditions,
        flt.state,
        today,
        cursor=Cursor.decode(cursor) if cursor else None,
        limit=limit + 1,  # one extra row tells whether there is a next page
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    counts = await repository.count_states(db, conditions, today)
    stats = await repository.count_states(
        db, repository.conditions_of(course_id, LearnersFilter()), today
    )
    total = {
        None: counts.all,
        LearnerState.ACTIVE: counts.active,
        LearnerState.COMPLETED: counts.completed,
        LearnerState.OVERDUE: counts.overdue,
        LearnerState.REMOVED: counts.removed,
        LearnerState.NOT_STARTED: counts.not_started,
        LearnerState.IN_PROGRESS: counts.in_progress,
    }
    return CourseLearnersPage(
        items=[_learner(r.enrollment, r.user, r.department_name, today) for r in rows],
        page=PageInfo(
            next_cursor=rows[-1].cursor.encode() if has_more else None, has_more=has_more
        ),
        total_count=total[flt.state],
        counts=counts,
        stats=stats,
    )


EXPORT_LIMIT = 10_000
_TYPE = {EnrollmentType.SELF: "Tự đăng ký", EnrollmentType.ASSIGNED: "Được chỉ định"}
_STATUS = {
    EnrollmentStatus.ACTIVE: "Đang học",
    EnrollmentStatus.COMPLETED: "Hoàn thành",
    EnrollmentStatus.REMOVED: "Đã gỡ",
}


async def export_learners(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, flt: LearnersFilter
) -> tuple[bytes, str]:
    """The learners tab as a workbook, with its filters (UC-21 step 5); audited as an export of
    personal data. The file and its title."""
    course = await managed_course(db, user, course_id)
    today = today_in_vietnam()
    rows = await repository.list_learners(
        db,
        repository.conditions_of(course_id, flt),
        flt.state,
        today,
        cursor=None,
        limit=EXPORT_LIMIT,
    )
    content = xlsx.workbook(
        [
            xlsx.Sheet(
                "Người học",
                [
                    "Họ và tên",
                    "Email",
                    "Mã nhân viên",
                    "Phòng ban",
                    "Loại",
                    "Trạng thái",
                    "Tiến độ (%)",
                    "Hạn hoàn thành",
                    "Quá hạn",
                    "Tham gia lúc",
                    "Hoàn thành lúc",
                    "Gỡ lúc",
                    "Lý do gỡ",
                ],
                [
                    [
                        r.user.full_name,
                        r.user.email,
                        r.user.employee_code,
                        r.department_name,
                        _TYPE[r.enrollment.type],
                        _STATUS[r.enrollment.status],
                        r.enrollment.progress_pct,
                        r.enrollment.due_date,
                        "Có" if due_state(r.enrollment, today) == DueState.OVERDUE else "",
                        r.enrollment.enrolled_at,
                        r.enrollment.completed_at,
                        r.enrollment.removed_at,
                        r.enrollment.removed_reason,
                    ]
                    for r in rows
                ],
                widths=[28, 32, 14, 24, 16, 14, 12, 16, 10, 18, 18, 18, 30],
            )
        ]
    )
    audit.record(
        db,
        user.user_id,
        "report.export",
        "course",
        course.id,
        after={"kind": "learners", "rows": len(rows), "filter": flt.as_audit()},
    )
    await db.commit()
    return content, f"nguoi-hoc-{course.code or course.slug}"


async def list_assignable(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, q: str | None, *, limit: int
) -> list[AssignableUser]:
    await owned_course(db, user, course_id)
    return [
        AssignableUser(
            id=u.id,
            full_name=u.full_name,
            email=u.email,
            department_name=department,
            enrollment_type=enrollment.type if enrollment else None,
            enrollment_status=enrollment.status if enrollment else None,
        )
        for u, department, enrollment in await repository.find_assignable(
            db, course_id, q, limit=limit
        )
    ]


# ---------- Assigning


@dataclass
class _People:
    """Who the input names. A person named twice counts once, by the first of: chosen, in the
    file, in a department (the closest one chosen), in a group (the first one by id)."""

    users: dict[uuid.UUID, User] = field(default_factory=dict)
    departments: dict[uuid.UUID, uuid.UUID] = field(default_factory=dict)  # user → chosen one
    groups: dict[uuid.UUID, uuid.UUID] = field(default_factory=dict)  # user → chosen group
    identifiers: dict[uuid.UUID, str] = field(default_factory=dict)  # user → as written
    unmatched: list[str] = field(default_factory=list)


@dataclass
class _Plan:
    create: list[uuid.UUID] = field(default_factory=list)
    convert: list[Enrollment] = field(default_factory=list)
    restore: list[Enrollment] = field(default_factory=list)
    skipped: list[SkippedUser] = field(default_factory=list)


async def _find_people(db: AsyncSession, data: AssignLearnersInput) -> _People:
    people = _People()
    wanted = set(data.user_ids)
    found = await repository.users_by_id(db, wanted) if wanted else []
    if len(found) != len(wanted):
        raise _invalid("userIds", "NOT_FOUND")
    people.users = {u.id: u for u in found}
    await _add_identifiers(db, data.identifiers, people)
    await _add_departments(db, data, people)
    await _add_groups(db, data, people)
    return people


async def _add_groups(db: AsyncSession, data: AssignLearnersInput, people: _People) -> None:
    chosen = sorted(set(data.group_ids))
    if not chosen:
        return
    groups = (
        await db.scalars(
            select(UserGroup).where(UserGroup.id.in_(chosen), UserGroup.deleted_at.is_(None))
        )
    ).all()
    if len(groups) != len(chosen):
        raise _invalid("groupIds", "NOT_FOUND")
    for group in sorted(groups, key=lambda g: g.id):
        members = (await db.scalars(select(User).where(User.id.in_(member_ids(group))))).all()
        for member in members:
            if member.id not in people.users:
                people.users[member.id] = member
                people.groups[member.id] = group.id


async def _add_identifiers(db: AsyncSession, identifiers: list[str], people: _People) -> None:
    written: dict[str, str] = {}  # in lower case → as written, blank and repeated ones dropped
    for raw in identifiers:
        # PostgreSQL text cannot hold NUL.
        if text := raw.replace("\x00", "").strip():
            written.setdefault(text.lower(), text)
    if not written:
        return
    matched = set()
    for user in await repository.users_by_identifier(db, written.keys()):
        for key in (user.email.lower(), (user.employee_code or "").lower()):
            if key in written:
                matched.add(key)
                people.identifiers.setdefault(user.id, written[key])
        people.users.setdefault(user.id, user)
    people.unmatched = [text for key, text in written.items() if key not in matched]


async def _add_departments(db: AsyncSession, data: AssignLearnersInput, people: _People) -> None:
    chosen = set(data.department_ids)
    if not chosen:
        return
    tree = await repository.department_parents(db)
    if any(id_ not in tree or not tree[id_][1] for id_ in chosen):
        raise _invalid("departmentIds", "NOT_FOUND")

    def closest_chosen(id_: uuid.UUID) -> uuid.UUID | None:
        if not data.include_sub_departments:
            return id_ if id_ in chosen else None
        seen: set[uuid.UUID] = set()  # a cycle in the tree must not loop forever
        current: uuid.UUID | None = id_
        while current and current not in seen:
            if current in chosen:
                return current
            seen.add(current)
            current = tree[current][0]
        return None

    reached = {id_: by for id_ in tree if (by := closest_chosen(id_))}
    for user in await repository.active_users_in(db, reached.keys()):
        if user.id not in people.users and user.department_id:
            people.users[user.id] = user
            people.departments[user.id] = reached[user.department_id]


async def _plan(db: AsyncSession, course_id: uuid.UUID, people: _People, *, lock: bool) -> _Plan:
    plan = _Plan()
    enrollments = {
        e.user_id: e
        for e in await repository.enrollments_of(db, course_id, people.users.keys(), lock=lock)
    }
    for user in sorted(people.users.values(), key=lambda u: (u.full_name, u.id)):
        enrollment = enrollments.get(user.id)
        if user.status != UserStatus.ACTIVE:
            plan.skipped.append(_skipped(user, people, SkipReason.USER_DISABLED))
        elif enrollment is None:
            plan.create.append(user.id)
        elif enrollment.status == EnrollmentStatus.REMOVED:
            plan.restore.append(enrollment)
        elif enrollment.type == EnrollmentType.SELF:
            plan.convert.append(enrollment)
        else:
            plan.skipped.append(_skipped(user, people, SkipReason.ALREADY_ASSIGNED))
    return plan


def _skipped(user: User, people: _People, reason: SkipReason) -> SkippedUser:
    return SkippedUser(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        identifier=people.identifiers.get(user.id),
        reason=reason,
    )


def _result(plan: _Plan, people: _People) -> AssignLearnersResult:
    return AssignLearnersResult(
        assigned=len(plan.create) + len(plan.convert) + len(plan.restore),
        created=len(plan.create),
        converted=len(plan.convert),
        restored=len(plan.restore),
        skipped=plan.skipped,
        unmatched=people.unmatched,
    )


def _check_published(course: Course) -> None:
    if course.status != CourseStatus.PUBLISHED:
        raise ProblemError(422, "ASSIGN_NOT_PUBLISHED", "Khóa học chưa xuất bản")


async def preview_assignment(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: AssignLearnersInput
) -> AssignLearnersResult:
    """What ``assign_learners`` would do now. Nothing is written."""
    _check_published(await owned_course(db, user, course_id))
    _check_due_date(data.due_date)
    people = await _find_people(db, data)
    return _result(await _plan(db, course_id, people, lock=False), people)


async def assign_learners(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: AssignLearnersInput
) -> AssignLearnersResult:
    """New learners join, those who joined by themselves become ASSIGNED and keep their
    progress (7b), removed ones come back to it (7f), assigned ones are left alone (7c)."""
    # Locked: nobody can join, archive the course or assign to it until this is done.
    course = await owned_course(db, user, course_id, lock=True)
    _check_published(course)
    _check_due_date(data.due_date)
    people = await _find_people(db, data)
    plan = await _plan(db, course_id, people, lock=True)

    by_department = await _assign_departments(db, user, course_id, data)
    by_group = await _assign_groups(db, user, course_id, data)
    by_user: dict[uuid.UUID, uuid.UUID] = {}
    for user_id in [*plan.create, *(e.user_id for e in (*plan.convert, *plan.restore))]:
        if department_id := people.departments.get(user_id):
            by_user[user_id] = by_department[department_id]
            continue
        if group_id := people.groups.get(user_id):
            by_user[user_id] = by_group[group_id]
            continue
        by_user[user_id] = uuid7()
        db.add(
            CourseAssignment(
                id=by_user[user_id],
                course_id=course_id,
                target=AssignmentTarget.USER,
                user_id=user_id,
                due_date=data.due_date,
                assigned_by=user.user_id,
            )
        )
    await db.flush()

    if plan.create:
        await db.execute(
            insert(Enrollment),
            [
                {
                    "id": uuid7(),
                    "user_id": user_id,
                    "course_id": course_id,
                    "type": EnrollmentType.ASSIGNED,
                    "assignment_id": by_user[user_id],
                    "due_date": data.due_date,
                    "enrolled_by": user.user_id,
                }
                for user_id in plan.create
            ],
        )
    for enrollment in (*plan.convert, *plan.restore):
        enrollment.type = EnrollmentType.ASSIGNED
        enrollment.assignment_id = by_user[enrollment.user_id]
        enrollment.due_date = data.due_date
        enrollment.enrolled_by = user.user_id
    for enrollment in plan.restore:
        # A course finished before the removal stays finished.
        enrollment.status = (
            EnrollmentStatus.COMPLETED if enrollment.completed_at else EnrollmentStatus.ACTIVE
        )
        enrollment.removed_at = None
        enrollment.removed_by = None
        enrollment.removed_reason = None

    await notify_assigned(
        db,
        [*plan.create, *(e.user_id for e in (*plan.convert, *plan.restore))],
        course,
        data.due_date,
    )
    audit.record(
        db,
        user.user_id,
        "enrollment.assign",
        "course",
        course_id,
        after={
            "dueDate": data.due_date.isoformat() if data.due_date else None,
            "departmentIds": sorted(str(id_) for id_ in by_department),
            "includeSubDepartments": data.include_sub_departments,
            "groupIds": sorted(str(id_) for id_ in by_group),
            "created": [str(id_) for id_ in plan.create],
            "converted": [str(e.user_id) for e in plan.convert],
            "restored": [str(e.user_id) for e in plan.restore],
        },
    )
    result = _result(plan, people)
    await db.commit()
    return result


async def _assign_departments(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: AssignLearnersInput
) -> dict[uuid.UUID, uuid.UUID]:
    """The new assignment of each chosen department. It replaces the one still active, so that
    whoever joins the department later gets one due date (7a)."""
    chosen = set(data.department_ids)
    if not chosen:
        return {}
    await db.execute(
        update(CourseAssignment)
        .where(
            CourseAssignment.course_id == course_id,
            CourseAssignment.department_id.in_(chosen),
            CourseAssignment.is_active,
        )
        .values(is_active=False, deactivated_at=datetime.now(UTC), deactivated_by=user.user_id)
    )
    ids = {department_id: uuid7() for department_id in chosen}
    db.add_all(
        CourseAssignment(
            id=id_,
            course_id=course_id,
            target=AssignmentTarget.DEPARTMENT,
            department_id=department_id,
            include_sub_departments=data.include_sub_departments,
            due_date=data.due_date,
            assigned_by=user.user_id,
        )
        for department_id, id_ in ids.items()
    )
    return ids


async def _assign_groups(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: AssignLearnersInput
) -> dict[uuid.UUID, uuid.UUID]:
    """Like departments: the new assignment of each chosen group replaces the active one."""
    chosen = set(data.group_ids)
    if not chosen:
        return {}
    await db.execute(
        update(CourseAssignment)
        .where(
            CourseAssignment.course_id == course_id,
            CourseAssignment.group_id.in_(chosen),
            CourseAssignment.is_active,
        )
        .values(is_active=False, deactivated_at=datetime.now(UTC), deactivated_by=user.user_id)
    )
    ids = {group_id: uuid7() for group_id in chosen}
    db.add_all(
        CourseAssignment(
            id=id_,
            course_id=course_id,
            target=AssignmentTarget.GROUP,
            group_id=group_id,
            due_date=data.due_date,
            assigned_by=user.user_id,
        )
        for group_id, id_ in ids.items()
    )
    return ids


# ---------- One learner


async def _open_enrollment(
    db: AsyncSession, user: CurrentUser, enrollment_id: uuid.UUID
) -> Enrollment:
    """Locked until commit; 404 unless the user teaches its course, 403 unless they own it."""
    enrollment = await db.get(Enrollment, enrollment_id, with_for_update=True)
    if enrollment is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy người học")
    await owned_course(db, user, enrollment.course_id)
    return enrollment


async def _saved(db: AsyncSession, enrollment: Enrollment) -> CourseLearner:
    learner = await db.get_one(User, enrollment.user_id)
    department = await db.get(Department, learner.department_id) if learner.department_id else None
    view = _learner(
        enrollment, learner, department.name if department else None, today_in_vietnam()
    )
    await db.commit()
    return view


async def set_due_date(
    db: AsyncSession, user: CurrentUser, enrollment_id: uuid.UUID, due_date: date | None
) -> CourseLearner:
    """UC-15 7e. Only for someone assigned who is still studying: nobody else has a due date."""
    enrollment = await _open_enrollment(db, user, enrollment_id)
    if (enrollment.type, enrollment.status) != (EnrollmentType.ASSIGNED, EnrollmentStatus.ACTIVE):
        raise ProblemError(
            409, "DUE_DATE_NOT_ALLOWED", "Chỉ đổi được hạn của người được chỉ định đang học"
        )
    before = enrollment.due_date
    if due_date != before:
        _check_due_date(due_date)
        enrollment.due_date = due_date
        audit.record(
            db,
            user.user_id,
            "enrollment.due_date",
            "enrollment",
            enrollment.id,
            before={"dueDate": before.isoformat() if before else None},
            after={"dueDate": due_date.isoformat() if due_date else None},
        )
    return await _saved(db, enrollment)


async def remove_learner(
    db: AsyncSession, user: CurrentUser, enrollment_id: uuid.UUID, reason: str
) -> CourseLearner:
    """UC-15 7f: progress, attempts and certificates stay; only an instructor brings the
    learner back."""
    enrollment = await _open_enrollment(db, user, enrollment_id)
    if enrollment.status == EnrollmentStatus.REMOVED:
        raise ProblemError(409, "LEARNER_ALREADY_REMOVED", "Người học đã được gỡ khỏi khóa")
    before = enrollment.status
    enrollment.status = EnrollmentStatus.REMOVED
    enrollment.removed_at = datetime.now(UTC)
    enrollment.removed_by = user.user_id
    enrollment.removed_reason = reason
    audit.record(
        db,
        user.user_id,
        "enrollment.remove",
        "enrollment",
        enrollment.id,
        before={"status": before.value},
        after={"status": EnrollmentStatus.REMOVED.value, "reason": reason},
    )
    return await _saved(db, enrollment)
