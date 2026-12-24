"""Home of the Learning space (SCR-L01): what to go on with, what is due, the exams near."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import Course, CourseStatus
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus, ProgressStatus
from xlearn_core.common.due import DueState
from xlearn_core.modules.courses import service as courses
from xlearn_core.modules.courses.repository import CatalogFilter
from xlearn_core.modules.exams import exam_lock
from xlearn_core.modules.exams import repository as exams_repository
from xlearn_core.modules.exams import service as exams
from xlearn_core.modules.exams.repository import MyExamsFilter
from xlearn_core.modules.exams.schemas import ExamState
from xlearn_core.modules.home.schemas import HomeExam, HomeLesson, HomeResume, LearnerHome
from xlearn_core.modules.learning import certificates, service
from xlearn_core.modules.learning.certificates import MyCertificatesFilter
from xlearn_core.modules.learning.repository import MyEnrollmentsFilter
from xlearn_core.modules.learning.schemas import EnrollmentRow

TODO_SHOWN = 5
EXAMS_SHOWN = 4
CERTIFICATES_SHOWN = 3
SUGGESTIONS_SHOWN = 4
# Unfinished courses read per status; a learner has a handful.
READ = 50

_URGENCY = {DueState.OVERDUE: 0, DueState.DUE_SOON: 1, DueState.NONE: 2}


async def get_home(db: AsyncSession, user_id: uuid.UUID) -> LearnerHome:
    unfinished: list[EnrollmentRow] = []
    total = 0
    for status in (ProgressStatus.IN_PROGRESS, ProgressStatus.NOT_STARTED):
        page = await service.list_my_enrollments(
            db, user_id, MyEnrollmentsFilter(status=status), cursor=None, limit=READ
        )
        unfinished += page.items
        total += page.total_count
    # Stable: those with a date by that date, then those begun, last studied first.
    unfinished.sort(
        key=lambda e: (
            _URGENCY[e.due_state],
            e.due_date.toordinal() if e.due_date and e.due_state != DueState.NONE else 0,
        )
    )

    resume = await _resume(db, user_id, unfinished)
    todo = [e for e in unfinished if resume is None or e.id != resume.enrollment.id]
    mine = await certificates.list_my_certificates(
        db, user_id, MyCertificatesFilter(), cursor=None, limit=CERTIFICATES_SHOWN
    )
    catalog = await courses.list_catalog(
        db, user_id, CatalogFilter(not_joined=True), cursor=None, limit=SUGGESTIONS_SHOWN
    )
    return LearnerHome(
        resume=resume,
        todo=todo[:TODO_SHOWN],
        todo_count=total - (1 if resume else 0),
        overdue=sum(e.due_state == DueState.OVERDUE for e in unfinished),
        due_soon=sum(e.due_state == DueState.DUE_SOON for e in unfinished),
        exams=await _exams(db, user_id),
        certificates=mine.items,
        certificate_count=mine.counts.all,
        expiring_certificates=mine.counts.expiring,
        suggestions=catalog.items,
    )


async def _resume(
    db: AsyncSession, user_id: uuid.UUID, unfinished: list[EnrollmentRow]
) -> HomeResume | None:
    """The course studied last; before any was opened, the most urgent one."""
    last = await db.scalar(
        select(Enrollment.id)
        .join(Course, Course.id == Enrollment.course_id)
        .where(
            Enrollment.user_id == user_id,
            Enrollment.status == EnrollmentStatus.ACTIVE,
            Enrollment.last_lesson_id.is_not(None),
            Course.status == CourseStatus.PUBLISHED,
        )
        .order_by(Enrollment.last_accessed_at.desc().nulls_last(), Enrollment.id.desc())
        .limit(1)
    )
    row = next((e for e in unfinished if e.id == last), unfinished[0] if unfinished else None)
    if row is None:
        return None
    detail = await courses.get_course_by_slug(db, user_id, row.course_slug)
    wanted = detail.enrollment.resume_lesson_id if detail.enrollment else None
    lesson = next((x for m in detail.modules for x in m.lessons if x.id == wanted), None)
    return HomeResume(
        enrollment=row,
        lesson=HomeLesson(
            id=lesson.id,
            title=lesson.title,
            type=lesson.type,
            estimated_minutes=lesson.estimated_minutes,
        )
        if lesson
        else None,
    )


async def _exams(db: AsyncSession, user_id: uuid.UUID) -> list[HomeExam]:
    """Open ones the learner can still take, the first to close first, then upcoming ones. An
    exam with no attempt left has nothing to do here."""
    now = datetime.now(UTC)
    taking = {
        exam.id
        for attempt, exam in await exams_repository.in_progress(db, user_id)
        if exam_lock.deadline(attempt, exam) > now
    }
    rows: list[HomeExam] = []
    for state in (ExamState.ONGOING, ExamState.UPCOMING):
        page = await exams.list_my_exams(
            db, user_id, MyExamsFilter(state=state), cursor=None, limit=READ
        )
        rows += [
            HomeExam(**exam.model_dump(), taking=exam.id in taking)
            for exam in page.items
            if exam.id in taking or exam.attempts_used < exam.max_attempts
        ]
    rows.sort(key=lambda e: not e.taking)  # stable
    return rows[:EXAMS_SHOWN]
