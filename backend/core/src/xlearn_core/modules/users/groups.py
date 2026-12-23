"""User groups (UC-22 step 5): static groups with stored members, dynamic groups by
department and job title (5a). Admins change them; instructors read them to assign courses and
exam candidates. Deleting is soft and refused while a course assignment or an exam that is not
archived uses the group (5c)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import ColumnElement, Select, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, standing_assignments
from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.content import Course
from xlearn_core.common.db.models.core import (
    Department,
    JobTitle,
    User,
    UserGroup,
    UserGroupMember,
    UserGroupType,
    UserStatus,
)
from xlearn_core.common.db.models.exam import Exam, ExamAssignee, ExamStatus
from xlearn_core.common.db.models.learning import CourseAssignment
from xlearn_core.common.pagination import Cursor, PageInfo, after
from xlearn_core.common.user_groups import member_ids
from xlearn_core.modules.users.schemas import (
    GroupCriteria,
    GroupMember,
    GroupMembersChange,
    GroupMembersPage,
    GroupMembersResult,
    GroupUsage,
    GroupUseItem,
    UserGroupCreate,
    UserGroupDetail,
    UserGroupRow,
    UserGroupUpdate,
)
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError


def _not_found() -> ProblemError:
    return ProblemError(404, "NOT_FOUND", "Không tìm thấy nhóm người dùng")


async def _group(db: AsyncSession, group_id: uuid.UUID, *, lock: bool = False) -> UserGroup:
    query = select(UserGroup).where(UserGroup.id == group_id, UserGroup.deleted_at.is_(None))
    if lock:
        query = query.with_for_update()
    group = await db.scalar(query)
    if group is None:
        raise _not_found()
    return group


def _course_uses(group_id: uuid.UUID) -> Select[uuid.UUID, str]:
    return (
        select(Course.id, Course.title)
        .where(
            Course.id.in_(
                select(CourseAssignment.course_id).where(
                    CourseAssignment.group_id == group_id, CourseAssignment.is_active
                )
            ),
            Course.deleted_at.is_(None),
        )
        .order_by(Course.title)
    )


def _exam_uses(group_id: uuid.UUID) -> Select[uuid.UUID, str]:
    return (
        select(Exam.id, Exam.title)
        .where(
            Exam.id.in_(select(ExamAssignee.exam_id).where(ExamAssignee.group_id == group_id)),
            Exam.status != ExamStatus.ARCHIVED,
        )
        .order_by(Exam.title)
    )


async def _row(db: AsyncSession, group: UserGroup) -> UserGroupRow:
    members = await db.scalar(select(func.count()).select_from(member_ids(group).subquery()))
    courses = await db.scalar(select(func.count()).select_from(_course_uses(group.id).subquery()))
    exams = await db.scalar(select(func.count()).select_from(_exam_uses(group.id).subquery()))
    return UserGroupRow(
        id=group.id,
        name=group.name,
        description=group.description,
        type=group.type,
        criteria=GroupCriteria.model_validate(group.criteria) if group.criteria else None,
        member_count=members or 0,
        usage=GroupUsage(courses=courses or 0, exams=exams or 0),
        updated_at=group.updated_at,
    )


async def list_groups(
    db: AsyncSession, q: str | None, group_type: UserGroupType | None
) -> list[UserGroupRow]:
    """By name. Few groups exist, so no paging; member counts are computed now."""
    query = select(UserGroup).where(UserGroup.deleted_at.is_(None)).order_by(UserGroup.name)
    if q:
        query = query.where(plain_search(q, UserGroup.name, UserGroup.description))
    if group_type:
        query = query.where(UserGroup.type == group_type)
    return [await _row(db, g) for g in (await db.scalars(query)).all()]


async def get_group(db: AsyncSession, group_id: uuid.UUID) -> UserGroupDetail:
    group = await _group(db, group_id)
    row = await _row(db, group)
    used = [
        GroupUseItem(kind="COURSE", id=i, title=t)
        for i, t in await db.execute(_course_uses(group.id))
    ] + [
        GroupUseItem(kind="EXAM", id=i, title=t) for i, t in await db.execute(_exam_uses(group.id))
    ]
    return UserGroupDetail(**row.model_dump(), used_by=used)


async def _check_name(db: AsyncSession, name: str, group_id: uuid.UUID | None) -> None:
    query = select(UserGroup.id).where(
        func.lower(UserGroup.name) == name.lower(), UserGroup.deleted_at.is_(None)
    )
    if group_id:
        query = query.where(UserGroup.id != group_id)
    if await db.scalar(query):
        raise ProblemError(
            409,
            "GROUP_NAME_TAKEN",
            "Đã có nhóm tên này",
            errors=[FieldError(field="name", code="GROUP_NAME_TAKEN")],
        )


async def _check_criteria(db: AsyncSession, criteria: GroupCriteria | None) -> GroupCriteria:
    if criteria is None or not (criteria.department_ids or criteria.job_title_ids):
        raise ProblemError(
            422,
            "GROUP_CRITERIA_EMPTY",
            "Nhóm động cần ít nhất một phòng ban hoặc chức danh",
            errors=[FieldError(field="criteria", code="GROUP_CRITERIA_EMPTY")],
        )
    departments = set(criteria.department_ids)
    if departments and len(
        (await db.scalars(select(Department.id).where(Department.id.in_(departments)))).all()
    ) != len(departments):
        raise ProblemError(422, "UNKNOWN_DEPARTMENT", "Phòng ban không tồn tại")
    titles = set(criteria.job_title_ids)
    if titles and len(
        (await db.scalars(select(JobTitle.id).where(JobTitle.id.in_(titles)))).all()
    ) != len(titles):
        raise ProblemError(422, "UNKNOWN_JOB_TITLE", "Chức danh không tồn tại")
    return GroupCriteria(
        department_ids=sorted(departments),
        include_sub_departments=criteria.include_sub_departments,
        job_title_ids=sorted(titles),
    )


def _criteria_json(criteria: GroupCriteria) -> dict[str, object]:
    return criteria.model_dump(mode="json", by_alias=True)


async def create_group(
    db: AsyncSession, actor_id: uuid.UUID, body: UserGroupCreate
) -> UserGroupDetail:
    await _check_name(db, body.name, None)
    criteria = None
    if body.type == UserGroupType.DYNAMIC:
        criteria = _criteria_json(await _check_criteria(db, body.criteria))
    group = UserGroup(
        id=uuid7(),
        name=body.name,
        description=body.description or None,
        type=body.type,
        criteria=criteria,
        created_by=actor_id,
    )
    db.add(group)
    await db.flush()
    audit.record(
        db,
        actor_id,
        "user_group.create",
        "user_group",
        group.id,
        after={"name": group.name, "type": group.type.value, "criteria": criteria},
    )
    await db.commit()
    return await get_group(db, group.id)


async def update_group(
    db: AsyncSession, actor_id: uuid.UUID, group_id: uuid.UUID, body: UserGroupUpdate
) -> UserGroupDetail:
    group = await _group(db, group_id, lock=True)
    before = {"name": group.name, "description": group.description, "criteria": group.criteria}
    sent = body.model_fields_set
    if "name" in sent and body.name is not None:
        await _check_name(db, body.name, group.id)
        group.name = body.name
    if "description" in sent:
        group.description = body.description or None
    if "criteria" in sent:
        if group.type == UserGroupType.STATIC:
            raise ProblemError(
                409, "GROUP_NOT_DYNAMIC", "Nhóm tĩnh không có tiêu chí", detail="type STATIC"
            )
        group.criteria = _criteria_json(await _check_criteria(db, body.criteria))
        await db.flush()
        members = (await db.scalars(member_ids(group))).all()
        await standing_assignments.apply_to(db, members, actor_id)  # UC-15 7a
    after_ = {"name": group.name, "description": group.description, "criteria": group.criteria}
    if after_ != before:
        group.updated_at = datetime.now(UTC)
        audit.record(
            db, actor_id, "user_group.update", "user_group", group.id, before=before, after=after_
        )
    await db.commit()
    return await get_group(db, group.id)


async def delete_group(db: AsyncSession, actor_id: uuid.UUID, group_id: uuid.UUID) -> None:
    group = await _group(db, group_id, lock=True)
    courses = len((await db.execute(_course_uses(group.id))).all())
    exams = len((await db.execute(_exam_uses(group.id))).all())
    if courses or exams:
        raise ProblemError(
            409,
            "GROUP_IN_USE",
            "Nhóm đang được dùng để chỉ định khóa học hoặc gán thí sinh",
            extensions={"courses": courses, "exams": exams},
        )
    now = datetime.now(UTC)
    group.deleted_at = now
    group.deleted_by = actor_id
    group.updated_at = now
    audit.record(db, actor_id, "user_group.delete", "user_group", group.id)
    await db.commit()


async def list_members(
    db: AsyncSession, group_id: uuid.UUID, q: str | None, *, cursor: str | None, limit: int
) -> GroupMembersPage:
    """Active members, newest account first; a dynamic group's are computed now."""
    group = await _group(db, group_id)
    conditions: list[ColumnElement[bool]] = [User.id.in_(member_ids(group))]
    if q:
        conditions.append(plain_search(q, User.full_name, User.email, User.employee_code))
    total = await db.scalar(select(func.count()).select_from(User).where(*conditions))
    query = (
        select(User, Department.name, JobTitle.name)
        .outerjoin(Department, Department.id == User.department_id)
        .outerjoin(JobTitle, JobTitle.id == User.job_title_id)
        .where(*conditions)
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(limit + 1)
    )
    if cursor:
        query = query.where(
            after(
                Cursor.decode(cursor), literal(0), User.__table__.c.created_at, User.__table__.c.id
            )
        )
    rows = (await db.execute(query)).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    last = rows[-1][0] if rows else None
    return GroupMembersPage(
        items=[
            GroupMember(
                id=u.id,
                full_name=u.full_name,
                email=u.email,
                employee_code=u.employee_code,
                department_name=d,
                job_title_name=j,
            )
            for u, d, j in rows
        ],
        page=PageInfo(
            next_cursor=Cursor(0, last.created_at, last.id).encode() if has_more and last else None,
            has_more=has_more,
        ),
        total_count=total or 0,
    )


async def resolve_people(
    db: AsyncSession, identifiers: list[str]
) -> tuple[set[uuid.UUID], list[str]]:
    """Active users named by id, email or employee code; and what matched nobody."""
    ids: set[uuid.UUID] = set()
    emails: dict[str, str] = {}
    codes: dict[str, str] = {}
    for raw in identifiers:
        text = raw.strip()
        if not text:
            continue
        try:
            ids.add(uuid.UUID(text))
            continue
        except ValueError:
            pass
        if "@" in text:
            emails[text.lower()] = text
        else:
            codes[text.upper()] = text
    found: set[uuid.UUID] = set()
    matched: set[str] = set()
    query = select(User.id, User.email, User.employee_code).where(
        User.status == UserStatus.ACTIVE,
        (User.id.in_(ids))
        | (func.lower(User.email).in_(list(emails)))
        | (func.upper(User.employee_code).in_(list(codes))),
    )
    for user_id, email, code in await db.execute(query):
        found.add(user_id)
        matched.add(email.lower())
        if code:
            matched.add(code.upper())
        matched.add(str(user_id))
    missing = [t for k, t in emails.items() if k not in matched]
    missing += [t for k, t in codes.items() if k not in matched]
    missing += [str(i) for i in ids if str(i) not in matched]
    return found, missing


async def change_members(
    db: AsyncSession, actor_id: uuid.UUID, group_id: uuid.UUID, body: GroupMembersChange
) -> GroupMembersResult:
    """STATIC only (5b: what matches nobody is reported, the rest is added)."""
    group = await _group(db, group_id, lock=True)
    if group.type != UserGroupType.STATIC:
        raise ProblemError(409, "GROUP_NOT_STATIC", "Thành viên của nhóm động tính theo tiêu chí")
    found, missing = await resolve_people(db, body.add)
    current = set(
        (
            await db.scalars(
                select(UserGroupMember.user_id).where(UserGroupMember.group_id == group.id)
            )
        ).all()
    )
    to_add = found - current
    for user_id in to_add:
        db.add(UserGroupMember(group_id=group.id, user_id=user_id, added_by=actor_id))
    to_remove = set(body.remove) & current - found
    for user_id in to_remove:
        member = await db.get(UserGroupMember, (group.id, user_id))
        if member:
            await db.delete(member)
    if to_add:
        await db.flush()
        await standing_assignments.apply_to(db, to_add, actor_id)  # UC-15 7a
    if to_add or to_remove:
        group.updated_at = datetime.now(UTC)
        audit.record(
            db,
            actor_id,
            "user_group.members",
            "user_group",
            group.id,
            after={"added": len(to_add), "removed": len(to_remove)},
        )
    await db.commit()
    return GroupMembersResult(
        added=len(to_add),
        already_in=len(found & current),
        removed=len(to_remove),
        not_found=missing,
    )
