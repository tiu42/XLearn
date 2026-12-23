"""Data access for the Exams module (schema exam). Imports nothing related to AI (10.6)."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, case, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.bank import (
    Question,
    QuestionStatus,
    QuestionTopic,
    QuestionType,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import Course
from xlearn_core.common.db.models.exam import (
    Exam,
    ExamAnswer,
    ExamAssignee,
    ExamAttempt,
    ExamAttemptQuestion,
    ExamAttemptStatus,
    ExamOverride,
    ExamQuestion,
    ExamRule,
    ExamStatus,
)
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus
from xlearn_core.common.departments import own_and_above
from xlearn_core.common.pagination import Cursor, after
from xlearn_core.common.user_groups import groups_of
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
        ended = or_(
            Exam.status == ExamStatus.ARCHIVED,
            and_(Exam.close_at.is_not(None), Exam.close_at <= now),
        )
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
            (ended, func.coalesce(Exam.close_at, Exam.published_at, Exam.created_at)),
            (and_(started, Exam.close_at.is_not(None)), Exam.close_at),
            (Exam.open_at.is_not(None), Exam.open_at),
            else_=func.coalesce(Exam.published_at, Exam.created_at),
        )


def _candidate(user_id: uuid.UUID) -> ColumnElement[bool]:
    """Published, and the user is a candidate (UC-20 step 4): named, in a targeted department
    or one below it, in a targeted user group (UC-22), or enrolled (active or completed) in a
    targeted course. Also when the user has taken it already, so a learner removed from the
    course still finds it; that is all that remains of an archived exam, which counts as
    ended."""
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
                ExamAssignee.group_id.in_(groups_of(user_id)),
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
    return or_(
        and_(Exam.status == ExamStatus.PUBLISHED, or_(assigned, attempted)),
        and_(Exam.status == ExamStatus.ARCHIVED, attempted),
    )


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


async def lock_candidate(db: AsyncSession, exam_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Until the transaction ends: two requests of one candidate cannot both start an attempt."""
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"exam:{exam_id}:{user_id}", 0)))
    )


async def share_exam(db: AsyncSession, exam_id: uuid.UUID) -> None:
    """Until the transaction ends the instructor cannot change the exam (UC-20 waits), and what
    was changed before is read again."""
    await db.scalar(
        select(Exam)
        .where(Exam.id == exam_id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )


# ---------- Drawing a paper (UC-11 step 3)


@dataclass(frozen=True)
class Drawn:
    """A question an attempt may be given: APPROVED, for exams, its current version."""

    question_id: uuid.UUID
    type: QuestionType
    version: QuestionVersion


def _eligible() -> Select[uuid.UUID, QuestionType, QuestionVersion]:
    return (
        select(Question.id, Question.type, QuestionVersion)
        .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
        .where(
            Question.status == QuestionStatus.APPROVED,
            Question.usage.in_((QuestionUsage.EXAM, QuestionUsage.BOTH)),
        )
    )


async def list_fixed(db: AsyncSession, exam_id: uuid.UUID) -> list[ExamQuestion]:
    rows = await db.scalars(
        select(ExamQuestion).where(ExamQuestion.exam_id == exam_id).order_by(ExamQuestion.position)
    )
    return list(rows)


async def list_rules(db: AsyncSession, exam_id: uuid.UUID) -> list[ExamRule]:
    rows = await db.scalars(
        select(ExamRule).where(ExamRule.exam_id == exam_id).order_by(ExamRule.id)
    )
    return list(rows)


async def eligible_questions(
    db: AsyncSession, question_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, Drawn]:
    if not question_ids:
        return {}
    rows = await db.execute(_eligible().where(Question.id.in_(question_ids)))
    return {qid: Drawn(qid, qtype, version) for qid, qtype, version in rows}


async def draw(db: AsyncSession, rule: ExamRule, exclude: Collection[uuid.UUID]) -> list[Drawn]:
    """Up to ``rule.question_count`` questions of its topic and difficulty, at random."""
    query = (
        _eligible()
        .join(QuestionTopic, QuestionTopic.question_id == Question.id)
        .where(QuestionTopic.topic_id == rule.topic_id)
        .order_by(func.random())
        .limit(rule.question_count)
    )
    if rule.difficulty is not None:
        query = query.where(Question.difficulty == rule.difficulty)
    if exclude:
        query = query.where(Question.id.not_in(exclude))
    return [Drawn(qid, qtype, version) for qid, qtype, version in await db.execute(query)]


# ---------- Attempts


async def find_attempt(
    db: AsyncSession, attempt_id: uuid.UUID, user_id: uuid.UUID, *, lock: bool = False
) -> ExamAttempt | None:
    """The caller's attempt; None for someone else's. ``lock``: FOR UPDATE."""
    query = (
        select(ExamAttempt)
        .where(ExamAttempt.id == attempt_id, ExamAttempt.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if lock:
        query = query.with_for_update()
    return await db.scalar(query)


async def lock_in_progress(db: AsyncSession, exam_id: uuid.UUID) -> list[ExamAttempt]:
    """Every attempt at the exam still in progress, FOR UPDATE, always in the same order."""
    rows = await db.scalars(
        select(ExamAttempt)
        .where(ExamAttempt.exam_id == exam_id, ExamAttempt.status == ExamAttemptStatus.IN_PROGRESS)
        .order_by(ExamAttempt.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def list_passed(db: AsyncSession, exam_id: uuid.UUID) -> list[ExamAttempt]:
    """Every graded and passed attempt at the exam, the first ones of each user first."""
    rows = await db.scalars(
        select(ExamAttempt)
        .where(
            ExamAttempt.exam_id == exam_id,
            ExamAttempt.status == ExamAttemptStatus.GRADED,
            ExamAttempt.passed.is_(True),
        )
        .order_by(ExamAttempt.user_id, ExamAttempt.attempt_no)
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def in_progress(db: AsyncSession, user_id: uuid.UUID) -> list[tuple[ExamAttempt, Exam]]:
    """Every attempt of the user still in progress, whatever the exam."""
    rows = await db.execute(
        select(ExamAttempt, Exam)
        .join(Exam, Exam.id == ExamAttempt.exam_id)
        .where(
            ExamAttempt.user_id == user_id,
            ExamAttempt.status == ExamAttemptStatus.IN_PROGRESS,
        )
    )
    return [(attempt, exam) for attempt, exam in rows]


async def course_title(db: AsyncSession, course_id: uuid.UUID | None) -> str | None:
    if course_id is None:
        return None
    return await db.scalar(select(Course.title).where(Course.id == course_id))


@dataclass(frozen=True)
class PaperRow:
    question: ExamAttemptQuestion
    version: QuestionVersion
    type: QuestionType
    answer: ExamAnswer | None


async def list_paper(db: AsyncSession, attempt_id: uuid.UUID) -> list[PaperRow]:
    rows = await db.execute(
        select(ExamAttemptQuestion, QuestionVersion, Question.type, ExamAnswer)
        .join(QuestionVersion, QuestionVersion.id == ExamAttemptQuestion.question_version_id)
        .join(Question, Question.id == ExamAttemptQuestion.question_id)
        .outerjoin(
            ExamAnswer,
            and_(
                ExamAnswer.attempt_id == ExamAttemptQuestion.attempt_id,
                ExamAnswer.position == ExamAttemptQuestion.position,
            ),
        )
        .where(ExamAttemptQuestion.attempt_id == attempt_id)
        .order_by(ExamAttemptQuestion.position)
        .execution_options(populate_existing=True)
    )
    return [PaperRow(aq, version, qtype, answer) for aq, version, qtype, answer in rows]


async def find_paper_question(
    db: AsyncSession, attempt_id: uuid.UUID, position: int
) -> tuple[ExamAttemptQuestion, QuestionType] | None:
    row = (
        await db.execute(
            select(ExamAttemptQuestion, Question.type)
            .join(Question, Question.id == ExamAttemptQuestion.question_id)
            .where(
                ExamAttemptQuestion.attempt_id == attempt_id,
                ExamAttemptQuestion.position == position,
            )
        )
    ).one_or_none()
    return (row[0], row[1]) if row else None


async def save_answer(
    db: AsyncSession, attempt_id: uuid.UUID, position: int, values: dict[str, Any]
) -> None:
    """Inserts the answer or updates only the given columns: two saves of one question in
    flight never lose the other's field."""
    stmt = insert(ExamAnswer).values(attempt_id=attempt_id, position=position, **values)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=[ExamAnswer.attempt_id, ExamAnswer.position],
            set_={key: stmt.excluded[key] for key in values},
        )
    )


async def last_saved_at(db: AsyncSession, attempt_id: uuid.UUID) -> datetime | None:
    return await db.scalar(
        select(func.max(ExamAnswer.saved_at)).where(ExamAnswer.attempt_id == attempt_id)
    )
