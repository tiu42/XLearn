"""Home of the Teaching space (SCR-I01): what waits for the user, how their courses are doing
and the exams near. An admin has every course and exam."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from xlearn_core.common import learner_states
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    Course,
    CoursePublishRequest,
    CourseStatus,
    PublishRequestStatus,
)
from xlearn_core.common.db.models.core import User
from xlearn_core.common.db.models.exam import Exam, ExamAttempt, ExamAttemptStatus
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus
from xlearn_core.common.due import today_in_vietnam
from xlearn_core.common.managed_courses import managed_by, owned_by
from xlearn_core.common.question_banks import managed_exam, owned_exam
from xlearn_core.modules.exams import authoring_repository as exams
from xlearn_core.modules.exams.authoring_schemas import AuthoringExamState
from xlearn_core.modules.home.schemas import (
    TeachingCourse,
    TeachingExam,
    TeachingHome,
    TeachingTask,
    TeachingTaskKind,
)
from xlearn_core.modules.reports.schemas import LearnerStates

TASKS_SHOWN = 20
COURSES_SHOWN = 6
EXAMS_SHOWN = 5


async def get_home(db: AsyncSession, user: CurrentUser) -> TeachingHome:
    now = datetime.now(UTC)
    counts = {
        status: n
        for status, n in await db.execute(
            select(Course.status, func.count()).where(managed_by(user)).group_by(Course.status)
        )
    }
    tasks = [*await _course_tasks(db, user), *await _exam_tasks(db, user, now)]
    order = list(TeachingTaskKind)
    # Within a kind, what has waited longest first.
    tasks.sort(key=lambda t: (order.index(t.kind), t.at or now))
    return TeachingHome(
        published=counts.get(CourseStatus.PUBLISHED, 0),
        drafts=counts.get(CourseStatus.DRAFT, 0),
        tasks=tasks[:TASKS_SHOWN],
        task_count=len(tasks),
        courses=await _courses(db, user),
        exams=await _exams(db, user, now),
    )


async def _course_tasks(db: AsyncSession, user: CurrentUser) -> list[TeachingTask]:
    """At most one per course: what its latest request asks for, else edits not published."""
    requester, decider = aliased(User), aliased(User)
    latest = (
        select(CoursePublishRequest)
        .ext(distinct_on(CoursePublishRequest.course_id))
        .order_by(
            CoursePublishRequest.course_id,
            CoursePublishRequest.requested_at.desc(),
            CoursePublishRequest.id.desc(),
        )
        .subquery()
    )
    rows = await db.execute(
        select(
            Course.id,
            Course.title,
            Course.status,
            Course.has_unpublished_changes,
            Course.updated_at,
            owned_by(user).label("is_owner"),
            latest.c.status.label("request"),
            latest.c.requested_by,
            latest.c.requested_at,
            latest.c.decided_at,
            requester.full_name.label("requester"),
            decider.full_name.label("decider"),
        )
        .outerjoin(latest, latest.c.course_id == Course.id)
        .outerjoin(requester, requester.id == latest.c.requested_by)
        .outerjoin(decider, decider.id == latest.c.decided_by)
        .where(managed_by(user), Course.status != CourseStatus.ARCHIVED)
    )
    tasks: list[TeachingTask] = []
    for row in rows:
        changed = row.status == CourseStatus.PUBLISHED and row.has_unpublished_changes
        if row.request == PublishRequestStatus.PENDING:
            if not row.is_owner:
                continue  # sent, nothing to do but wait
            kind, person, at = TeachingTaskKind.APPROVE_COURSE, row.requester, row.requested_at
        elif (
            row.request == PublishRequestStatus.REJECTED
            and row.requested_by == user.user_id
            and (changed or row.status == CourseStatus.DRAFT)
        ):
            kind, person, at = TeachingTaskKind.REQUEST_REJECTED, row.decider, row.decided_at
        elif changed:
            kind, person, at = TeachingTaskKind.PUBLISH_CHANGES, None, row.updated_at
        else:
            continue
        tasks.append(
            TeachingTask(
                kind=kind,
                id=row.id,
                title=row.title,
                count=None,
                person=person,
                at=at,
                is_owner=row.is_owner,
            )
        )
    return tasks


async def _exam_tasks(db: AsyncSession, user: CurrentUser, now: datetime) -> list[TeachingTask]:
    """Grading for whoever writes the paper; publishing the scores for the owner, once the exam
    is over and every attempt is graded."""
    waiting = func.count().filter(ExamAttempt.status == ExamAttemptStatus.PENDING_GRADING)
    oldest = func.min(ExamAttempt.submitted_at).filter(
        ExamAttempt.status == ExamAttemptStatus.PENDING_GRADING
    )
    state = exams.state_sql(now)
    rows = await db.execute(
        select(
            Exam.id,
            Exam.title,
            Exam.close_at,
            Exam.results_published_at,
            state.label("state"),
            owned_exam(user).label("is_owner"),
            waiting.label("waiting"),
            oldest.label("oldest"),
            func.count().label("submitted"),
        )
        .join(ExamAttempt, ExamAttempt.exam_id == Exam.id)
        .where(managed_exam(user), ExamAttempt.status.in_(exams.SUBMITTED))
        .group_by(Exam.id)
    )
    tasks: list[TeachingTask] = []
    for row in rows:
        if row.state == AuthoringExamState.ARCHIVED:
            continue
        if row.waiting:
            kind, count, at = TeachingTaskKind.GRADE_EXAM, row.waiting, row.oldest
        elif (
            row.is_owner
            and row.results_published_at is None
            and row.state == AuthoringExamState.ENDED
        ):
            kind, count, at = TeachingTaskKind.PUBLISH_RESULTS, row.submitted, row.close_at
        else:
            continue
        tasks.append(
            TeachingTask(
                kind=kind,
                id=row.id,
                title=row.title,
                count=count,
                person=None,
                at=at,
                is_owner=row.is_owner,
            )
        )
    return tasks


async def _courses(db: AsyncSession, user: CurrentUser) -> list[TeachingCourse]:
    today = today_in_vietnam()
    learners = func.count()
    overdue = func.count().filter(learner_states.overdue(today))
    rows = await db.execute(
        select(
            Course.id,
            Course.title,
            Course.code,
            learners.label("learners"),
            func.count().filter(learner_states.completed()).label("completed"),
            func.count().filter(learner_states.in_progress(today)).label("in_progress"),
            func.count().filter(learner_states.not_started(today)).label("not_started"),
            overdue.label("overdue"),
        )
        .join(Enrollment, Enrollment.course_id == Course.id)
        .where(
            managed_by(user),
            Course.status == CourseStatus.PUBLISHED,
            Enrollment.status != EnrollmentStatus.REMOVED,
        )
        .group_by(Course.id)
        .order_by(overdue.desc(), learners.desc(), Course.id)
        .limit(COURSES_SHOWN)
    )
    return [
        TeachingCourse(
            id=r.id,
            title=r.title,
            code=r.code,
            learners=r.learners,
            states=LearnerStates(
                completed=r.completed,
                in_progress=r.in_progress,
                not_started=r.not_started,
                overdue=r.overdue,
            ),
        )
        for r in rows
    ]


async def _exams(db: AsyncSession, user: CurrentUser, now: datetime) -> list[TeachingExam]:
    state = exams.state_sql(now)
    ongoing = state == AuthoringExamState.ONGOING.value
    rows = (
        await db.execute(
            select(Exam, Course.code, state)
            .outerjoin(Course, Course.id == Exam.course_id)
            .where(
                managed_exam(user),
                state.in_([AuthoringExamState.ONGOING.value, AuthoringExamState.UPCOMING.value]),
            )
            # Closing soonest, then opening soonest; those without a date after them.
            .order_by(
                case((ongoing, 0), else_=1),
                case((ongoing, Exam.close_at), else_=Exam.open_at).asc().nulls_last(),
                Exam.id,
            )
            .limit(EXAMS_SHOWN)
        )
    ).all()
    ids = [exam.id for exam, _, _ in rows]
    candidates = await exams.count_candidates(db, ids)
    attempts = await exams.count_attempts(db, ids)
    return [
        TeachingExam(
            id=exam.id,
            title=exam.title,
            course_code=code,
            state=AuthoringExamState(s),
            open_at=exam.open_at,
            close_at=exam.close_at,
            candidates=candidates.get(exam.id, 0),
            submitted=attempts[exam.id].submitted_users if exam.id in attempts else 0,
        )
        for exam, code, s in rows
    ]
