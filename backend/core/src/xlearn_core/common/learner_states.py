"""Where the learners of a course are, as the learners list and the course report count them:
completed, overdue, not started or in progress. Everyone not removed is in exactly one."""

from __future__ import annotations

from datetime import date

from sqlalchemy import ColumnElement, and_, not_

from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus


def is_untouched(enrollment: Enrollment) -> bool:
    """0 % and no lesson opened yet."""
    return enrollment.progress_pct == 0 and enrollment.last_lesson_id is None


def untouched() -> ColumnElement[bool]:
    return and_(Enrollment.progress_pct == 0, Enrollment.last_lesson_id.is_(None))


def completed() -> ColumnElement[bool]:
    return Enrollment.status == EnrollmentStatus.COMPLETED


def overdue(today: date) -> ColumnElement[bool]:
    return and_(
        Enrollment.status == EnrollmentStatus.ACTIVE,
        Enrollment.due_date.is_not(None),
        Enrollment.due_date < today,
    )


def not_started(today: date) -> ColumnElement[bool]:
    return and_(Enrollment.status == EnrollmentStatus.ACTIVE, not_(overdue(today)), untouched())


def in_progress(today: date) -> ColumnElement[bool]:
    return and_(
        Enrollment.status == EnrollmentStatus.ACTIVE, not_(overdue(today)), not_(untouched())
    )
