"""Due state of an enrollment (7.5): overdue, or due within 7 days. Completed courses
have none. The same rule twice: in Python for responses, in SQL for sorting."""

from __future__ import annotations

import enum
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import ColumnElement, and_, case

from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus

DUE_SOON = timedelta(days=7)
# Due dates are calendar days in Vietnam (UTC+7, no DST); a fixed offset needs no tzdata.
VIETNAM = timezone(timedelta(hours=7))


class DueState(enum.StrEnum):
    NONE = "NONE"
    DUE_SOON = "DUE_SOON"
    OVERDUE = "OVERDUE"


def today_in_vietnam() -> date:
    return datetime.now(VIETNAM).date()


def due_state(enrollment: Enrollment | None, today: date) -> DueState:
    if (
        enrollment is None
        or enrollment.due_date is None
        or enrollment.status != EnrollmentStatus.ACTIVE
    ):
        return DueState.NONE
    if enrollment.due_date < today:
        return DueState.OVERDUE
    return DueState.DUE_SOON if enrollment.due_date <= today + DUE_SOON else DueState.NONE


def due_rank(today: date) -> ColumnElement[int]:
    """0 overdue, 1 due soon, 2 neither."""
    active = Enrollment.status == EnrollmentStatus.ACTIVE
    return case(
        (and_(active, Enrollment.due_date < today), 0),
        (and_(active, Enrollment.due_date <= today + DUE_SOON), 1),
        else_=2,
    )
