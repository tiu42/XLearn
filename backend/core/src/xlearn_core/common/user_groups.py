"""Who is in a user group (UC-22 step 5, 5a), shared by the admin screens, course assignments
(UC-15) and exam candidates (UC-20).

A STATIC group has stored members. A DYNAMIC group's members are computed now from its
criteria {departmentIds[], includeSubDepartments, jobTitleIds[]}: AND between the two lists,
OR inside one; an empty list does not filter. Only active accounts count as members.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, cast, false, func, or_, select, true
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.types import Text

from xlearn_core.common.db.models.core import (
    User,
    UserGroup,
    UserGroupMember,
    UserGroupType,
    UserStatus,
)
from xlearn_core.common.departments import own_and_above, with_below


def criteria_lists(
    criteria: dict[str, Any] | None,
) -> tuple[list[uuid.UUID], bool, list[uuid.UUID]]:
    c = criteria or {}
    return (
        [uuid.UUID(str(i)) for i in c.get("departmentIds", [])],
        bool(c.get("includeSubDepartments", True)),
        [uuid.UUID(str(i)) for i in c.get("jobTitleIds", [])],
    )


def member_ids(group: UserGroup) -> Select[uuid.UUID]:
    """Ids of the active members of ``group`` now."""
    if group.type == UserGroupType.STATIC:
        return (
            select(UserGroupMember.user_id)
            .join(User, User.id == UserGroupMember.user_id)
            .where(UserGroupMember.group_id == group.id, User.status == UserStatus.ACTIVE)
        )
    departments, include_sub, job_titles = criteria_lists(group.criteria)
    conditions: list[ColumnElement[bool]] = [User.status == UserStatus.ACTIVE]
    if departments:
        if include_sub:
            reached = or_(*(User.department_id.in_(with_below(d)) for d in departments))
        else:
            reached = User.department_id.in_(departments)
        conditions.append(reached)
    if job_titles:
        conditions.append(User.job_title_id.in_(job_titles))
    if not departments and not job_titles:
        conditions.append(false())  # no criteria reaches nobody
    return select(User.id).where(*conditions)


def groups_of(user_id: uuid.UUID) -> Select[uuid.UUID]:
    """Ids of the groups the user is in now (for "is this person a candidate?")."""
    user = (
        select(User.department_id, User.job_title_id)
        .where(User.id == user_id, User.status == UserStatus.ACTIVE)
        .subquery()
    )
    above = select(
        func.array_agg(cast(own_and_above(user_id, "group_departments").subquery().c.id, Text))
    )
    departments = UserGroup.criteria["departmentIds"]
    jobs = UserGroup.criteria["jobTitleIds"]
    empty = func.jsonb_build_array()
    no_departments = func.jsonb_array_length(func.coalesce(departments, empty)) == 0
    no_jobs = func.jsonb_array_length(func.coalesce(jobs, empty)) == 0
    include_sub = func.coalesce(UserGroup.criteria["includeSubDepartments"].as_boolean(), true())
    department_match = or_(
        no_departments,
        and_(
            include_sub,
            departments.op("?|")(func.coalesce(above.scalar_subquery(), cast([], ARRAY(Text)))),
        ),
        and_(~include_sub, departments.op("?")(cast(user.c.department_id, Text))),
    )
    job_match = or_(no_jobs, jobs.op("?")(cast(user.c.job_title_id, Text)))
    dynamic = (
        select(UserGroup.id)
        .select_from(UserGroup)
        .join(user, true())
        .where(
            UserGroup.type == UserGroupType.DYNAMIC,
            UserGroup.deleted_at.is_(None),
            ~and_(no_departments, no_jobs),
            department_match,
            job_match,
        )
    )
    static = (
        select(UserGroupMember.group_id)
        .join(User, User.id == UserGroupMember.user_id)
        .join(UserGroup, UserGroup.id == UserGroupMember.group_id)
        .where(
            UserGroupMember.user_id == user_id,
            User.status == UserStatus.ACTIVE,
            UserGroup.deleted_at.is_(None),
        )
    )
    both = static.union(dynamic).subquery()
    return select(both.c.group_id)
