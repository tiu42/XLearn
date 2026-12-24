"""Data access for the learners of a course (UC-15 step 7)."""

from __future__ import annotations

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, Row, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import learner_states
from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.core import Department, User, UserStatus
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus, EnrollmentType
from xlearn_core.common.departments import with_below
from xlearn_core.common.due import due_rank
from xlearn_core.common.pagination import Cursor, after
from xlearn_core.modules.learning.learner_schemas import LearnerState, LearnerStateCounts


@dataclass(frozen=True)
class LearnersFilter:
    q: str | None = None
    state: LearnerState | None = None
    department_id: uuid.UUID | None = None
    type: EnrollmentType | None = None

    def as_audit(self) -> dict[str, str | None]:
        return {
            "q": self.q,
            "state": str(self.state) if self.state else None,
            "departmentId": str(self.department_id) if self.department_id else None,
            "type": str(self.type) if self.type else None,
        }


@dataclass(frozen=True)
class LearnerRow:
    enrollment: Enrollment
    user: User
    department_name: str | None
    cursor: Cursor


def _in_state(state: LearnerState | None, today: date) -> ColumnElement[bool]:
    status = Enrollment.status
    if state is None:
        return status != EnrollmentStatus.REMOVED
    if state == LearnerState.OVERDUE:
        return learner_states.overdue(today)
    if state == LearnerState.NOT_STARTED:
        return learner_states.not_started(today)
    if state == LearnerState.IN_PROGRESS:
        return learner_states.in_progress(today)
    return status == EnrollmentStatus(state.value)


async def count_states(
    db: AsyncSession, conditions: Sequence[ColumnElement[bool]], today: date
) -> LearnerStateCounts:
    def count(condition: ColumnElement[bool]) -> ColumnElement[int]:
        return func.count().filter(condition)

    active = _in_state(LearnerState.ACTIVE, today)
    row = (
        await db.execute(
            select(
                count(_in_state(None, today)),
                count(active),
                count(and_(active, Enrollment.type == EnrollmentType.ASSIGNED)),
                count(_in_state(LearnerState.COMPLETED, today)),
                count(_in_state(LearnerState.OVERDUE, today)),
                count(_in_state(LearnerState.REMOVED, today)),
                count(_in_state(LearnerState.NOT_STARTED, today)),
                count(_in_state(LearnerState.IN_PROGRESS, today)),
            )
            .select_from(Enrollment)
            .join(User, User.id == Enrollment.user_id)
            .where(*conditions)
        )
    ).one()
    return LearnerStateCounts(
        all=row[0],
        active=row[1],
        active_assigned=row[2],
        completed=row[3],
        overdue=row[4],
        removed=row[5],
        not_started=row[6],
        in_progress=row[7],
    )


def conditions_of(course_id: uuid.UUID, flt: LearnersFilter) -> list[ColumnElement[bool]]:
    """Everything but the state, which the tabs count."""
    conditions: list[ColumnElement[bool]] = [Enrollment.course_id == course_id]
    if flt.q:
        conditions.append(plain_search(flt.q, User.full_name, User.email, User.employee_code))
    if flt.department_id:
        conditions.append(User.department_id.in_(with_below(flt.department_id)))
    if flt.type:
        conditions.append(Enrollment.type == flt.type)
    return conditions


async def list_learners(
    db: AsyncSession,
    conditions: Sequence[ColumnElement[bool]],
    state: LearnerState | None,
    today: date,
    *,
    cursor: Cursor | None,
    limit: int,
) -> list[LearnerRow]:
    """Overdue first, then due soon, then the others; last joined first."""
    rank = due_rank(today)
    at: ColumnElement[Any] = Enrollment.__table__.c.enrolled_at
    id_: ColumnElement[Any] = Enrollment.__table__.c.id
    query = (
        select(Enrollment, User, Department.name, rank.label("rank"))
        .join(User, User.id == Enrollment.user_id)
        .outerjoin(Department, Department.id == User.department_id)
        .where(*conditions, _in_state(state, today))
        .order_by("rank", at.desc(), id_.desc())
        .limit(limit)
    )
    if cursor:
        query = query.where(after(cursor, rank, at, id_))
    return [
        LearnerRow(enrollment, user, department, Cursor(r, enrollment.enrolled_at, enrollment.id))
        for enrollment, user, department, r in await db.execute(query)
    ]


async def find_assignable(
    db: AsyncSession, course_id: uuid.UUID, q: str | None, *, limit: int
) -> Sequence[Row[User, str | None, Enrollment | None]]:
    """Active users by name, each with their enrollment in the course."""
    query = (
        select(User, Department.name, Enrollment)
        .outerjoin(Department, Department.id == User.department_id)
        .outerjoin(
            Enrollment, and_(Enrollment.user_id == User.id, Enrollment.course_id == course_id)
        )
        .where(User.status == UserStatus.ACTIVE)
        .order_by(User.full_name, User.id)
        .limit(limit)
    )
    if q:
        query = query.where(plain_search(q, User.full_name, User.email, User.employee_code))
    return (await db.execute(query)).all()


async def users_by_id(db: AsyncSession, ids: Collection[uuid.UUID]) -> Sequence[User]:
    return (await db.scalars(select(User).where(User.id.in_(ids)))).all()


async def users_by_identifier(db: AsyncSession, identifiers: Collection[str]) -> Sequence[User]:
    """By email or employee code; ``identifiers`` in lower case."""
    return (
        await db.scalars(
            select(User).where(
                or_(
                    func.lower(User.email).in_(identifiers),
                    func.lower(User.employee_code).in_(identifiers),
                )
            )
        )
    ).all()


async def active_users_in(
    db: AsyncSession, department_ids: Collection[uuid.UUID]
) -> Sequence[User]:
    return (
        await db.scalars(
            select(User).where(
                User.department_id.in_(department_ids), User.status == UserStatus.ACTIVE
            )
        )
    ).all()


async def department_parents(db: AsyncSession) -> dict[uuid.UUID, tuple[uuid.UUID | None, bool]]:
    """Parent and whether it is active, per department."""
    rows = await db.execute(select(Department.id, Department.parent_id, Department.is_active))
    return {id_: (parent, active) for id_, parent, active in rows}


async def enrollments_of(
    db: AsyncSession, course_id: uuid.UUID, user_ids: Collection[uuid.UUID], *, lock: bool
) -> Sequence[Enrollment]:
    """In id order, as lesson_completion locks them."""
    query = (
        select(Enrollment)
        .where(Enrollment.course_id == course_id, Enrollment.user_id.in_(user_ids))
        .order_by(Enrollment.id)
    )
    if lock:
        query = query.with_for_update()
    return (await db.scalars(query)).all()
