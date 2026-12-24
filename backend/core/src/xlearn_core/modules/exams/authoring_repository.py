"""Data access for managing exams (UC-20). Imports nothing related to AI (10.6)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Row,
    Select,
    Subquery,
    and_,
    case,
    delete,
    exists,
    func,
    literal,
    null,
    or_,
    select,
    union_all,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.bank import (
    Question,
    QuestionDifficulty,
    QuestionStatus,
    QuestionTopic,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import Course, Topic
from xlearn_core.common.db.models.core import Department, User, UserGroup, UserStatus
from xlearn_core.common.db.models.exam import (
    Exam,
    ExamAnswer,
    ExamAssignee,
    ExamAttempt,
    ExamAttemptStatus,
    ExamInstructor,
    ExamOverride,
    ExamQuestion,
    ExamRule,
    ExamStatus,
)
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus
from xlearn_core.common.instructors import InstructorRow, course_instructors, may_own
from xlearn_core.common.managed_courses import managed_by
from xlearn_core.common.pagination import Cursor, after
from xlearn_core.common.question_banks import Bank, managed_exam
from xlearn_core.common.user_groups import member_ids
from xlearn_core.modules.exams.authoring_schemas import AuthoringExamState, CandidateState

SUBMITTED = (
    ExamAttemptStatus.SUBMITTED,
    ExamAttemptStatus.PENDING_GRADING,
    ExamAttemptStatus.GRADED,
)


def state_sql(now: datetime) -> ColumnElement[str]:
    return case(
        (Exam.status == ExamStatus.DRAFT, AuthoringExamState.DRAFT.value),
        (Exam.status == ExamStatus.ARCHIVED, AuthoringExamState.ARCHIVED.value),
        (Exam.close_at <= now, AuthoringExamState.ENDED.value),
        (Exam.open_at <= now, AuthoringExamState.ONGOING.value),
        else_=AuthoringExamState.UPCOMING.value,
    )


async def find_exam(
    db: AsyncSession, user: CurrentUser, exam_id: uuid.UUID, *, lock: bool
) -> Exam | None:
    """``lock``: one writer at a time, while candidates may still save, submit and get their
    certificate (those only need the key of the row); starting an attempt waits."""
    query = select(Exam).where(Exam.id == exam_id, managed_exam(user))
    if lock:
        query = query.with_for_update(of=Exam, key_share=True).execution_options(
            populate_existing=True
        )
    found: Exam | None = await db.scalar(query)
    return found


# ---------- The list


@dataclass(frozen=True)
class ExamFilter:
    q: str | None = None
    state: AuthoringExamState | None = None
    course_id: uuid.UUID | None = None


@dataclass(frozen=True)
class ExamListRow:
    exam: Exam
    course: Course | None
    state: AuthoringExamState


async def list_exams(
    db: AsyncSession,
    user: CurrentUser,
    flt: ExamFilter,
    *,
    now: datetime,
    cursor: Cursor | None,
    limit: int,
) -> tuple[list[ExamListRow], dict[AuthoringExamState, int]]:
    """Newest first. The counts per state ignore ``flt.state``, for the tabs."""
    state = state_sql(now)
    conditions = [managed_exam(user)]
    if flt.q:
        conditions.append(plain_search(flt.q, Exam.title, Course.title, Course.code))
    if flt.course_id:
        conditions.append(Exam.course_id == flt.course_id)
    base = select(Exam, Course, state).outerjoin(Course, Course.id == Exam.course_id)

    grouped = (
        select(state.label("state"))
        .select_from(Exam)
        .outerjoin(Course, Course.id == Exam.course_id)
        .where(*conditions)
        .subquery()
    )
    counts = {
        AuthoringExamState(s): n
        for s, n in await db.execute(
            select(grouped.c.state, func.count()).group_by(grouped.c.state)
        )
    }
    query = base.where(*conditions).order_by(Exam.created_at.desc(), Exam.id.desc()).limit(limit)
    if flt.state:
        query = query.where(state == literal(flt.state.value))
    if cursor:
        query = query.where(
            after(cursor, literal(0), Exam.__table__.c.created_at, Exam.__table__.c.id)
        )
    rows = await db.execute(query)
    return [ExamListRow(e, c, AuthoringExamState(s)) for e, c, s in rows], counts


@dataclass(frozen=True)
class ListStats:
    ongoing: int
    upcoming: int
    next_open_at: datetime | None
    pending_answers: int
    unpublished_results: int


async def list_stats(db: AsyncSession, user: CurrentUser, now: datetime) -> ListStats:
    state = state_sql(now)
    taken = exists().where(ExamAttempt.exam_id == Exam.id, ExamAttempt.status.in_(SUBMITTED))
    upcoming = state == AuthoringExamState.UPCOMING.value
    row = (
        await db.execute(
            select(
                func.count().filter(state == AuthoringExamState.ONGOING.value),
                func.count().filter(upcoming),
                func.min(Exam.open_at).filter(upcoming),
                func.count().filter(
                    state == AuthoringExamState.ENDED.value,
                    Exam.results_published_at.is_(None),
                    taken,
                ),
            )
            .select_from(Exam)
            .where(managed_exam(user))
        )
    ).one()
    pending = await db.scalar(
        _waiting_answers().join(Exam, Exam.id == ExamAttempt.exam_id).where(managed_exam(user))
    )
    return ListStats(row[0], row[1], row[2], pending or 0, row[3])


def _waiting_answers() -> Select[int]:
    """Answers waiting for a first grade."""
    return (
        select(func.count())
        .select_from(ExamAnswer)
        .join(ExamAttempt, ExamAttempt.id == ExamAnswer.attempt_id)
        .where(
            ExamAttempt.status == ExamAttemptStatus.PENDING_GRADING,
            ExamAnswer.auto_score.is_(None),
            ExamAnswer.manual_score.is_(None),
        )
    )


async def waiting_answers(db: AsyncSession, exam_id: uuid.UUID) -> int:
    return await db.scalar(_waiting_answers().where(ExamAttempt.exam_id == exam_id)) or 0


@dataclass(frozen=True)
class AttemptCounts:
    attempts: int = 0
    submitted_users: int = 0
    pending: int = 0


async def count_attempts(
    db: AsyncSession, exam_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, AttemptCounts]:
    rows = await db.execute(
        select(
            ExamAttempt.exam_id,
            func.count(),
            func.count(func.distinct(ExamAttempt.user_id)).filter(
                ExamAttempt.status.in_(SUBMITTED)
            ),
            func.count().filter(ExamAttempt.status == ExamAttemptStatus.PENDING_GRADING),
        )
        .where(ExamAttempt.exam_id.in_(exam_ids))
        .group_by(ExamAttempt.exam_id)
    )
    return {id_: AttemptCounts(n, users, pending) for id_, n, users, pending in rows}


# ---------- Candidates (step 4)


GroupTarget = tuple[uuid.UUID, uuid.UUID, UserGroup]  # exam, assignee, group


async def _group_targets(db: AsyncSession, exam_ids: Collection[uuid.UUID]) -> list[GroupTarget]:
    """The user groups among the targets (UC-22), loaded first: a dynamic group's members come
    from its criteria. A deleted group reaches nobody."""
    rows = await db.execute(
        select(ExamAssignee.exam_id, ExamAssignee.id, UserGroup)
        .join(UserGroup, UserGroup.id == ExamAssignee.group_id)
        .where(ExamAssignee.exam_id.in_(exam_ids), UserGroup.deleted_at.is_(None))
    )
    return [(e, a, g) for e, a, g in rows]


def _reached(exam_ids: Collection[uuid.UUID], groups: list[GroupTarget]) -> Subquery:
    """(exam_id, assignee_id, user_id): whom each target reaches now, active accounts only. The
    same rule as the learner's side (repository._candidate), read the other way round."""
    targets = select(
        ExamAssignee.id.label("assignee_id"), ExamAssignee.exam_id, ExamAssignee.department_id
    ).where(ExamAssignee.exam_id.in_(exam_ids), ExamAssignee.department_id.is_not(None))
    root = targets.cte("exam_departments", recursive=True)
    # UNION, not UNION ALL: a cycle in the department tree must not loop forever.
    tree = root.union(
        select(root.c.assignee_id, root.c.exam_id, Department.id).join(
            root, Department.parent_id == root.c.department_id
        )
    )
    by_person = select(ExamAssignee.exam_id, ExamAssignee.id, ExamAssignee.user_id).where(
        ExamAssignee.exam_id.in_(exam_ids), ExamAssignee.user_id.is_not(None)
    )
    by_department = select(tree.c.exam_id, tree.c.assignee_id, User.id).join(
        User, User.department_id == tree.c.department_id
    )
    by_course = (
        select(ExamAssignee.exam_id, ExamAssignee.id, Enrollment.user_id)
        .join(Enrollment, Enrollment.course_id == ExamAssignee.course_id)
        .where(
            ExamAssignee.exam_id.in_(exam_ids),
            Enrollment.status.in_([EnrollmentStatus.ACTIVE, EnrollmentStatus.COMPLETED]),
        )
    )
    by_group = [
        select(literal(exam_id), literal(assignee_id), members.c.id)
        for exam_id, assignee_id, group in groups
        for members in [member_ids(group).subquery()]
    ]
    everyone = union_all(by_person, by_department, by_course, *by_group).subquery()
    exam_id, assignee_id, user_id = everyone.c
    return (
        select(exam_id.label("exam_id"), assignee_id.label("assignee_id"), user_id.label("user_id"))
        .join(User, User.id == user_id)
        .where(User.status == UserStatus.ACTIVE)
        .subquery()
    )


async def count_candidates(
    db: AsyncSession, exam_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Nobody counted twice, however many targets reach them."""
    if not exam_ids:
        return {}
    reached = _reached(exam_ids, await _group_targets(db, exam_ids))
    rows = await db.execute(
        select(reached.c.exam_id, func.count(func.distinct(reached.c.user_id))).group_by(
            reached.c.exam_id
        )
    )
    return {exam_id: n for exam_id, n in rows}


async def count_by_target(db: AsyncSession, exam_id: uuid.UUID) -> dict[uuid.UUID, int]:
    reached = _reached([exam_id], await _group_targets(db, [exam_id]))
    rows = await db.execute(
        select(reached.c.assignee_id, func.count(func.distinct(reached.c.user_id))).group_by(
            reached.c.assignee_id
        )
    )
    return {assignee_id: n for assignee_id, n in rows}


async def is_candidate(db: AsyncSession, exam_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    """Reached by a target, or took the exam already."""
    reached = _reached([exam_id], await _group_targets(db, [exam_id]))
    return bool(
        await db.scalar(
            select(
                or_(
                    exists().where(reached.c.user_id == user_id),
                    exists().where(ExamAttempt.exam_id == exam_id, ExamAttempt.user_id == user_id),
                )
            )
        )
    )


async def list_targets(
    db: AsyncSession, exam_id: uuid.UUID
) -> Sequence[Row[ExamAssignee, Course, Department, User, str, UserGroup]]:
    own = Department.__table__.alias("own")
    return (
        await db.execute(
            select(ExamAssignee, Course, Department, User, own.c.name, UserGroup)
            .outerjoin(Course, Course.id == ExamAssignee.course_id)
            .outerjoin(Department, Department.id == ExamAssignee.department_id)
            .outerjoin(UserGroup, UserGroup.id == ExamAssignee.group_id)
            .outerjoin(User, User.id == ExamAssignee.user_id)
            .outerjoin(own, own.c.id == User.department_id)
            .where(ExamAssignee.exam_id == exam_id)
            .order_by(
                Course.title, Department.name, UserGroup.name, User.full_name, ExamAssignee.id
            )
        )
    ).all()


async def managed_course_ids(
    db: AsyncSession, user: CurrentUser, ids: Collection[uuid.UUID]
) -> set[uuid.UUID]:
    return set(await db.scalars(select(Course.id).where(Course.id.in_(ids), managed_by(user))))


async def department_ids(db: AsyncSession, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    return set(await db.scalars(select(Department.id).where(Department.id.in_(ids))))


async def group_ids(db: AsyncSession, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    return set(
        await db.scalars(
            select(UserGroup.id).where(UserGroup.id.in_(ids), UserGroup.deleted_at.is_(None))
        )
    )


async def active_user_ids(db: AsyncSession, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    return set(
        await db.scalars(select(User.id).where(User.id.in_(ids), User.status == UserStatus.ACTIVE))
    )


async def search_people(db: AsyncSession, q: str | None, limit: int) -> Sequence[Row[User, str]]:
    query = (
        select(User, Department.name)
        .outerjoin(Department, Department.id == User.department_id)
        .where(User.status == UserStatus.ACTIVE)
        .order_by(User.full_name, User.id)
        .limit(limit)
    )
    if q:
        query = query.where(plain_search(q, User.full_name, User.email, User.employee_code))
    return (await db.execute(query)).all()


async def person(db: AsyncSession, user_id: uuid.UUID) -> tuple[User, str | None]:
    row = (
        await db.execute(
            select(User, Department.name)
            .outerjoin(Department, Department.id == User.department_id)
            .where(User.id == user_id)
        )
    ).one()
    return row[0], row[1]


# ---------- The paper (step 3)


def _for_exams() -> ColumnElement[bool]:
    return and_(
        Question.status == QuestionStatus.APPROVED,
        Question.usage.in_((QuestionUsage.EXAM, QuestionUsage.BOTH)),
        Question.current_version_id.is_not(None),
    )


async def question_sources(
    db: AsyncSession, exam: Exam
) -> list[tuple[Topic, dict[QuestionDifficulty, int]]]:
    """The topics of the exam's bank with a question the exam could draw."""
    rows = await db.execute(
        select(Topic, Question.difficulty, func.count())
        .join(QuestionTopic, QuestionTopic.topic_id == Topic.id)
        .join(Question, Question.id == QuestionTopic.question_id)
        .where(Bank.of_exam(exam).has_topic(), _for_exams())
        .group_by(Topic.id, Question.difficulty)
        .order_by(Topic.position, Topic.name, Topic.id)
    )
    found: dict[uuid.UUID, tuple[Topic, dict[QuestionDifficulty, int]]] = {}
    for topic, difficulty, n in rows:
        found.setdefault(topic.id, (topic, {}))[1][difficulty] = n
    return list(found.values())


async def usable_questions(
    db: AsyncSession, exam: Exam, ids: Collection[uuid.UUID]
) -> set[uuid.UUID]:
    """Those of the exam's bank it may take."""
    return set(
        await db.scalars(
            select(Question.id).where(
                Question.id.in_(ids), Bank.of_exam(exam).has_question(), _for_exams()
            )
        )
    )


async def usable_topics(db: AsyncSession, exam: Exam, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    return set(
        await db.scalars(select(Topic.id).where(Topic.id.in_(ids), Bank.of_exam(exam).has_topic()))
    )


async def fixed_questions(
    db: AsyncSession, exam_id: uuid.UUID
) -> Sequence[Row[ExamQuestion, Question, QuestionVersion, bool]]:
    return (
        await db.execute(
            select(ExamQuestion, Question, QuestionVersion, _for_exams())
            .join(Question, Question.id == ExamQuestion.question_id)
            .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
            .where(ExamQuestion.exam_id == exam_id)
            .order_by(ExamQuestion.position)
        )
    ).all()


async def rules(db: AsyncSession, exam_id: uuid.UUID) -> Sequence[Row[ExamRule, Topic]]:
    return (
        await db.execute(
            select(ExamRule, Topic)
            .join(Topic, Topic.id == ExamRule.topic_id)
            .where(ExamRule.exam_id == exam_id)
            .order_by(ExamRule.id)
        )
    ).all()


async def pools(
    db: AsyncSession, topic_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, dict[uuid.UUID, QuestionDifficulty]]:
    """Per topic, the questions an exam can draw from it."""
    found: dict[uuid.UUID, dict[uuid.UUID, QuestionDifficulty]] = defaultdict(dict)
    if topic_ids:
        for topic_id, question_id, difficulty in await db.execute(
            select(QuestionTopic.topic_id, Question.id, Question.difficulty)
            .join(Question, Question.id == QuestionTopic.question_id)
            .where(QuestionTopic.topic_id.in_(topic_ids), _for_exams())
        ):
            found[topic_id][question_id] = difficulty
    return found


async def clear_paper(db: AsyncSession, exam_id: uuid.UUID) -> None:
    await db.execute(delete(ExamQuestion).where(ExamQuestion.exam_id == exam_id))
    await db.execute(delete(ExamRule).where(ExamRule.exam_id == exam_id))


async def delete_bank(db: AsyncSession, exam_id: uuid.UUID) -> None:
    """The exam's own bank, once its paper is gone: nothing else can use its questions."""
    questions = select(Question.id).where(Question.exam_id == exam_id).scalar_subquery()
    await db.execute(delete(QuestionTopic).where(QuestionTopic.question_id.in_(questions)))
    await db.execute(
        update(Question).where(Question.exam_id == exam_id).values(current_version_id=None)
    )
    await db.execute(delete(QuestionVersion).where(QuestionVersion.question_id.in_(questions)))
    await db.execute(delete(Question).where(Question.exam_id == exam_id))
    await db.execute(delete(Topic).where(Topic.exam_id == exam_id))


async def clear_targets(db: AsyncSession, exam_id: uuid.UUID) -> None:
    await db.execute(delete(ExamAssignee).where(ExamAssignee.exam_id == exam_id))


def _final_exam_is(exam_id: uuid.UUID) -> ColumnElement[bool]:
    """For learners now, or once the course is published again."""
    return or_(
        Course.final_exam_id == exam_id,
        Course.draft_info["final_exam_id"].astext == str(exam_id),
    )


async def is_final_exam(db: AsyncSession, exam_id: uuid.UUID) -> bool:
    return bool(
        await db.scalar(
            select(exists().where(_final_exam_is(exam_id), Course.deleted_at.is_(None)))
        )
    )


async def used_by_a_course(db: AsyncSession, exam_id: uuid.UUID) -> bool:
    """Also by a deleted one, whose row still points at it."""
    return bool(await db.scalar(select(exists().where(_final_exam_is(exam_id)))))


# ---------- Attempts (step 6)


@dataclass(frozen=True)
class CandidateFilter:
    q: str | None = None
    state: CandidateState | None = None
    # A row per attempt instead of per candidate; who has none is left out.
    per_attempt: bool = False


@dataclass(frozen=True)
class CandidateRow:
    user: User
    department: str | None
    state: CandidateState
    override: ExamOverride | None
    cursor: Cursor
    attempt_id: uuid.UUID | None = None  # with per_attempt


async def list_candidates(
    db: AsyncSession,
    exam_id: uuid.UUID,
    flt: CandidateFilter,
    *,
    cursor: Cursor | None,
    limit: int,
) -> tuple[list[CandidateRow], dict[CandidateState, int]]:
    """The candidates and whoever took the exam without being one any more: those waiting for a
    grade first, then the latest to start, then those who have not. With ``per_attempt``, the
    same for each attempt."""
    reached = _reached([exam_id], await _group_targets(db, [exam_id]))
    status = ExamAttempt.status
    each = select(
        ExamAttempt.user_id,
        ExamAttempt.id.label("attempt_id"),
        ExamAttempt.started_at,
        (status == ExamAttemptStatus.PENDING_GRADING).label("pending"),
        (status == ExamAttemptStatus.IN_PROGRESS).label("in_progress"),
    ).where(ExamAttempt.exam_id == exam_id)
    grouped_by_user = (
        select(
            ExamAttempt.user_id,
            null().label("attempt_id"),
            func.max(ExamAttempt.started_at).label("started_at"),
            func.bool_or(status == ExamAttemptStatus.PENDING_GRADING).label("pending"),
            func.bool_or(status == ExamAttemptStatus.IN_PROGRESS).label("in_progress"),
        )
        .where(ExamAttempt.exam_id == exam_id)
        .group_by(ExamAttempt.user_id)
    )
    taken = (each if flt.per_attempt else grouped_by_user).subquery()
    state: ColumnElement[str] = case(
        (taken.c.pending, CandidateState.PENDING_GRADING.value),
        (taken.c.in_progress, CandidateState.IN_PROGRESS.value),
        (taken.c.user_id.is_not(None), CandidateState.GRADED.value),
        else_=CandidateState.NOT_STARTED.value,
    )
    rank: ColumnElement[int] = case(
        (taken.c.pending, 0), (taken.c.user_id.is_not(None), 1), else_=2
    )
    at: ColumnElement[Any] = func.coalesce(taken.c.started_at, User.created_at)
    has_taken = taken.c.user_id.is_not(None)
    conditions = [
        has_taken if flt.per_attempt else or_(User.id.in_(select(reached.c.user_id)), has_taken)
    ]
    if flt.q:
        conditions.append(plain_search(flt.q, User.full_name, User.email, User.employee_code))
    grouped = (
        select(state.label("state"))
        .select_from(User)
        .outerjoin(taken, taken.c.user_id == User.id)
        .where(*conditions)
        .subquery()
    )
    counts = {
        CandidateState(s): n
        for s, n in await db.execute(
            select(grouped.c.state, func.count()).group_by(grouped.c.state)
        )
    }
    query = (
        select(User, Department.name, state, ExamOverride, rank, at, taken.c.attempt_id)
        .outerjoin(taken, taken.c.user_id == User.id)
        .outerjoin(Department, Department.id == User.department_id)
        .outerjoin(
            ExamOverride, and_(ExamOverride.exam_id == exam_id, ExamOverride.user_id == User.id)
        )
        .where(*conditions)
        .order_by(rank, at.desc(), User.id.desc())
        .limit(limit)
    )
    if flt.state:
        query = query.where(state == literal(flt.state.value))
    if cursor:
        query = query.where(after(cursor, rank, at, User.__table__.c.id))
    rows = await db.execute(query)
    return [
        CandidateRow(
            user, department, CandidateState(s), override, Cursor(r, a, user.id), attempt_id
        )
        for user, department, s, override, r, a, attempt_id in rows
    ], counts


async def attempts_of(
    db: AsyncSession, exam_id: uuid.UUID, user_ids: Collection[uuid.UUID] | None = None
) -> dict[uuid.UUID, list[ExamAttempt]]:
    query = select(ExamAttempt).where(ExamAttempt.exam_id == exam_id)
    if user_ids is not None:
        query = query.where(ExamAttempt.user_id.in_(user_ids))
    found: dict[uuid.UUID, list[ExamAttempt]] = defaultdict(list)
    for attempt in await db.scalars(query.order_by(ExamAttempt.attempt_no)):
        found[attempt.user_id].append(attempt)
    return found


async def next_pending(
    db: AsyncSession, exam_id: uuid.UUID, *, besides: uuid.UUID | None = None
) -> uuid.UUID | None:
    """The attempt that has waited longest for a grade."""
    query = (
        select(ExamAttempt.id)
        .where(
            ExamAttempt.exam_id == exam_id,
            ExamAttempt.status == ExamAttemptStatus.PENDING_GRADING,
        )
        .order_by(ExamAttempt.submitted_at, ExamAttempt.id)
        .limit(1)
    )
    if besides:
        query = query.where(ExamAttempt.id != besides)
    found: uuid.UUID | None = await db.scalar(query)
    return found


async def exam_of_attempt(db: AsyncSession, attempt_id: uuid.UUID) -> uuid.UUID | None:
    found: uuid.UUID | None = await db.scalar(
        select(ExamAttempt.exam_id).where(ExamAttempt.id == attempt_id)
    )
    return found


async def read_attempt(
    db: AsyncSession, attempt_id: uuid.UUID, *, lock: bool = False
) -> ExamAttempt | None:
    query = (
        select(ExamAttempt)
        .where(ExamAttempt.id == attempt_id)
        .execution_options(populate_existing=True)
    )
    if lock:
        query = query.with_for_update()
    found: ExamAttempt | None = await db.scalar(query)
    return found


async def grader_names(db: AsyncSession, ids: Collection[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    wanted = [id_ for id_ in ids if id_]
    if not wanted:
        return {}
    rows = await db.execute(select(User.id, User.full_name).where(User.id.in_(wanted)))
    return {id_: name for id_, name in rows}


async def find_override(
    db: AsyncSession, exam_id: uuid.UUID, user_id: uuid.UUID
) -> ExamOverride | None:
    found: ExamOverride | None = await db.scalar(
        select(ExamOverride).where(ExamOverride.exam_id == exam_id, ExamOverride.user_id == user_id)
    )
    return found


async def list_instructors(db: AsyncSession, exam: Exam) -> list[InstructorRow]:
    """Of an exam of a course, the course's; of another, its own. The owner first."""
    if exam.course_id:
        return await course_instructors(db, exam.course_id)
    rows = await db.execute(
        select(User, Department.name, ExamInstructor.is_owner, may_own())
        .join(ExamInstructor, ExamInstructor.user_id == User.id)
        .outerjoin(Department, Department.id == User.department_id)
        .where(ExamInstructor.exam_id == exam.id)
        .order_by(ExamInstructor.is_owner.desc(), ExamInstructor.assigned_at, User.id)
    )
    return [(user, department, is_owner, can_own) for user, department, is_owner, can_own in rows]
