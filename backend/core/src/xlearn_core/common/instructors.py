"""Who may teach or own a course or an exam (UC-15, 22/12/2026): an active user with the
Instructor, Training manager or Admin role teaches; only a training manager or an admin owns."""

from __future__ import annotations

import uuid
from typing import Literal, Self

from pydantic import ConfigDict, Field, model_validator
from sqlalchemy import ColumnElement, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import CourseInstructor
from xlearn_core.common.db.models.core import AppRole, Department, User, UserRole, UserStatus
from xlearn_core.common.schemas import ApiModel

# OWNER: the training manager in charge; INSTRUCTOR: invited to write the content (and grade an
# exam); null: a training manager looking at someone else's course (22/12/2026).
CourseRole = Literal["OWNER", "INSTRUCTOR"]
MAX_INSTRUCTORS = 20


class AuthoringInstructor(ApiModel):
    id: uuid.UUID
    full_name: str
    email: str
    department_name: str | None
    is_owner: bool
    # A training manager or an admin, so may be made the owner (22/12/2026).
    can_own: bool


# The user, their department's name, whether they own it, whether they may own it.
InstructorRow = tuple[User, str | None, bool, bool]


class InstructorInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    is_owner: bool


class InstructorsInput(ApiModel):
    """Everyone who teaches the course (or exam) from now on, exactly one of them the owner."""

    model_config = ConfigDict(extra="forbid")

    instructors: list[InstructorInput] = Field(min_length=1, max_length=MAX_INSTRUCTORS)

    @model_validator(mode="after")
    def _one_owner(self) -> Self:
        if len({i.user_id for i in self.instructors}) != len(self.instructors):
            raise ValueError("an instructor must not repeat")
        if sum(i.is_owner for i in self.instructors) != 1:
            raise ValueError("exactly one instructor owns the course")
        return self


_TEACHING = (AppRole.INSTRUCTOR, AppRole.TRAINING_MANAGER, AppRole.ADMIN)
_OWNING = (AppRole.TRAINING_MANAGER, AppRole.ADMIN)


def _active_with(roles: tuple[AppRole, ...]) -> ColumnElement[bool]:
    return and_(
        User.status == UserStatus.ACTIVE,
        User.id.in_(select(UserRole.user_id).where(UserRole.role.in_(roles))),
    )


def may_teach() -> ColumnElement[bool]:
    return _active_with(_TEACHING)


def may_own() -> ColumnElement[bool]:
    return _active_with(_OWNING)


def is_manager(user: CurrentUser) -> bool:
    """Creates courses and exams and sees every course (22/12/2026)."""
    return bool({"TRAINING_MANAGER", "ADMIN"} & user.roles)


def view(rows: list[InstructorRow]) -> list[AuthoringInstructor]:
    return [
        AuthoringInstructor(
            id=u.id,
            full_name=u.full_name,
            email=u.email,
            department_name=department,
            is_owner=is_owner,
            can_own=can_own,
        )
        for u, department, is_owner, can_own in rows
    ]


async def course_instructors(db: AsyncSession, course_id: uuid.UUID) -> list[InstructorRow]:
    """With department names and whether they own the course, the owner first."""
    rows = await db.execute(
        select(User, Department.name, CourseInstructor.is_owner, may_own())
        .join(CourseInstructor, CourseInstructor.user_id == User.id)
        .outerjoin(Department, Department.id == User.department_id)
        .where(CourseInstructor.course_id == course_id)
        .order_by(CourseInstructor.is_owner.desc(), CourseInstructor.assigned_at, User.id)
    )
    return [(user, department, is_owner, can_own) for user, department, is_owner, can_own in rows]
