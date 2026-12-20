"""Data access for the Exams module (schema exam). Imports nothing related to AI (10.6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.content import Course
from xlearn_core.common.db.models.exam import (
    Exam,
    ExamAssignee,
    ExamAttempt,
    ExamOverride,
    ExamQuestion,
    ExamRule,
    ExamStatus,
)
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus
from xlearn_core.common.departments import own_and_above
from xlearn_core.common.pagination import Cursor, after
from xlearn_core.modules.exams.schemas import ExamState


@dataclass(frozen=True)
class MyExamsFilter:
    q: str | None = None
    state: ExamState | None = None


@dataclass(frozen=True)
class MyExamRow:
    exam: Exam
    course_code: str | None
    state: ExamState
    question_count: int
    attempts_used: int
    extra_attempts: int
    extra_minutes: int
    cursor: Cursor


# Order of the list (Tất cả): ongoing, upcoming, ended.
ONGOING_CLOSING, ONGOING_OPEN_ENDED, UPCOMING_SCHEDULED, UPCOMING_UNSCHEDULED, ENDED = range(5)
# Ranks sorted by `at` ascending: the exam closing or opening soonest first.
ASCENDING_RANKS = frozenset({ONGOING_CLOSING, UPCOMING_SCHEDULED})


class _Timeline:
    """State, rank and sort time of an exam at ``now``. Only open_at and close_at count:
    opening or closing by hand writes them (20/12/2026)."""

    def __init__(self, now: datetime) -> None:
        ended = and_(Exam.close_at.is_not(None), Exam.close_at <= now)
        started = and_(Exam.open_at.is_not(None), Exam.open_at <= now)
        self.state: ColumnElement[str] = case(
            (ended, ExamState.ENDED.value),
            (started, ExamState.ONGOING.value),
            else_=ExamState.UPCOMING.value,
        )
        self.rank: ColumnElement[int] = case(
            (ended, ENDED),
            (and_(started, Exam.close_at.is_not(None)), ONGOING_CLOSING),
            (started, ONGOING_OPEN_ENDED),
            (Exam.open_at.is_not(None), UPCOMING_SCHEDULED),
            else_=UPCOMING_UNSCHEDULED,
        )
        # Never null: closing time, else opening time, else when it was published.
        self.at: ColumnElement[Any] = case(
            (ended, Exam.close_at),
            (and_(started, Exam.close_at.is_not(None)), Exam.close_at),
            (Exam.open_at.is_not(None), Exam.open_at),
            else_=func.coalesce(Exam.published_at, Exam.created_at),
        )


def _candidate(user_id: uuid.UUID) -> ColumnElement[bool]:
    """Published, and the user is a candidate (UC-20 step 4): named, in a targeted department
    or one below it, or enrolled (active or completed) in a targeted course. Also when the
    user has taken it already, so a learner removed from the course still finds it."""
    enrolled = select(Enrollment.course_id).where(
        Enrollment.user_id == user_id,
        Enrollment.status.in_([EnrollmentStatus.ACTIVE, EnrollmentStatus.COMPLETED]),
    )
    assigned = (
        select(ExamAssignee.id)
        .where(
            ExamAssignee.exam_id == Exam.id,
            or_(
                ExamAssignee.user_id == user_id,
                ExamAssignee.department_id.in_(own_and_above(user_id)),
                ExamAssignee.course_id.in_(enrolled),
            ),
        )
        .exists()
    )
    attempted = (
        select(ExamAttempt.id)
        .where(ExamAttempt.exam_id == Exam.id, ExamAttempt.user_id == user_id)
        .exists()
    )
    return and_(Exam.status == ExamStatus.PUBLISHED, or_(assigned, attempted))


def _question_count() -> ColumnElement[int]:
    """Fixed questions plus the random ones every attempt draws (UC-20 step 3)."""
    fixed = (
        select(func.count())
        .select_from(ExamQuestion)
        .where(ExamQuestion.exam_id == Exam.id)
        .scalar_subquery()
    )
    drawn = (
        select(func.coalesce(func.sum(ExamRule.question_count), 0))
        .where(ExamRule.exam_id == Exam.id)
        .scalar_subquery()
    )
    return fixed + drawn


async def list_my_exams(
    db: AsyncSession,
    user_id: uuid.UUID,
    flt: MyExamsFilter,
    *,
    now: datetime,
    cursor: Cursor | None,
    limit: int,
) -> tuple[list[MyExamRow], dict[ExamState, int]]:
    """Up to ``limit`` rows after ``cursor``: ongoing (closing soonest first, then those
    without a closing time), upcoming (opening soonest first, then the unscheduled ones),
    then ended (latest first). The counts per state ignore ``flt.state``, for the tabs."""
    timeline = _Timeline(now)
    conditions = [_candidate(user_id)]
    if flt.q:
        conditions.append(plain_search(flt.q, Exam.title, Course.title, Course.code))

    grouped = (
        select(timeline.state.label("state"))
        .select_from(Exam)
        .outerjoin(Course, Course.id == Exam.course_id)
        .where(*conditions)
        .subquery()
    )
    counts = {
        ExamState(s): n
        for s, n in await db.execute(
            select(grouped.c.state, func.count()).group_by(grouped.c.state)
        )
    }

    rank, at = timeline.rank, timeline.at
    ascending = rank.in_(ASCENDING_RANKS)
    attempts_used = (
        select(func.count())
        .select_from(ExamAttempt)
        .where(ExamAttempt.exam_id == Exam.id, ExamAttempt.user_id == user_id)
        .scalar_subquery()
    )
    query = (
        select(
            Exam,
            Course.code,
            timeline.state,
            _question_count(),
            attempts_used,
            func.coalesce(ExamOverride.extra_attempts, 0),
            func.coalesce(ExamOverride.extra_minutes, 0),
            rank,
            at,
        )
        .outerjoin(Course, Course.id == Exam.course_id)
        .outerjoin(
            ExamOverride,
            and_(ExamOverride.exam_id == Exam.id, ExamOverride.user_id == user_id),
        )
        .where(*conditions)
        .order_by(
            rank,
            case((ascending, at)).asc(),
            case((~ascending, at)).desc(),
            Exam.id.desc(),
        )
        .limit(limit)
    )
    if flt.state:
        query = query.where(timeline.state == literal(flt.state.value))
    if cursor:
        query = query.where(
            after(
                cursor,
                rank,
                at,
                Exam.__table__.c.id,
                ascending=cursor.rank in ASCENDING_RANKS,
            )
        )
    rows = await db.execute(query)
    return [
        MyExamRow(
            exam=exam,
            course_code=code,
            state=ExamState(state),
            question_count=questions,
            attempts_used=used,
            extra_attempts=extra_attempts,
            extra_minutes=extra_minutes,
            cursor=Cursor(r, a, exam.id),
        )
        for exam, code, state, questions, used, extra_attempts, extra_minutes, r, a in rows
    ], counts


@dataclass(frozen=True)
class MyExam:
    exam: Exam
    course_code: str | None
    course_title: str | None
    state: ExamState
    question_count: int
    extra_attempts: int
    extra_minutes: int


async def get_my_exam(
    db: AsyncSession, exam_id: uuid.UUID, user_id: uuid.UUID, *, now: datetime
) -> MyExam | None:
    """The exam, if the user is one of its candidates (the same rule as the list)."""
    timeline = _Timeline(now)
    row = (
        await db.execute(
            select(
                Exam,
                Course.code,
                Course.title,
                timeline.state,
                _question_count(),
                func.coalesce(ExamOverride.extra_attempts, 0),
                func.coalesce(ExamOverride.extra_minutes, 0),
            )
            .outerjoin(Course, Course.id == Exam.course_id)
            .outerjoin(
                ExamOverride,
                and_(ExamOverride.exam_id == Exam.id, ExamOverride.user_id == user_id),
            )
            .where(Exam.id == exam_id, _candidate(user_id))
        )
    ).one_or_none()
    if row is None:
        return None
    exam, code, course_title, state, questions, attempts, minutes = row
    return MyExam(
        exam=exam,
        course_code=code,
        course_title=course_title,
        state=ExamState(state),
        question_count=questions,
        extra_attempts=attempts,
        extra_minutes=minutes,
    )


async def my_attempts(
    db: AsyncSession, exam_id: uuid.UUID, user_id: uuid.UUID
) -> list[ExamAttempt]:
    """The user's attempts at the exam, first one first."""
    rows = await db.scalars(
        select(ExamAttempt)
        .where(ExamAttempt.exam_id == exam_id, ExamAttempt.user_id == user_id)
        .order_by(ExamAttempt.attempt_no)
    )
    return list(rows)
