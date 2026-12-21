"""Who may teach a course (UC-15): an active user with the Instructor or the Admin role."""

from __future__ import annotations

from sqlalchemy import ColumnElement, and_, select

from xlearn_core.common.db.models.core import AppRole, User, UserRole, UserStatus


def may_teach() -> ColumnElement[bool]:
    return and_(
        User.status == UserStatus.ACTIVE,
        User.id.in_(
            select(UserRole.user_id).where(UserRole.role.in_((AppRole.INSTRUCTOR, AppRole.ADMIN)))
        ),
    )
