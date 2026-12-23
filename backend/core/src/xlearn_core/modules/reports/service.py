"""Course reports (UC-21; Figma 351:19203, 351:19651, 351:20106). Read-only aggregates over
enrolments, lesson progress, quiz and question attempts and exam attempts, for who manages the
course (owner, invited instructor, admin)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Subquery,
    and_,
    distinct,
    func,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, xlsx
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.certificates import state_of
from xlearn_core.common.db.models.bank import Question, QuestionTopic, QuestionVersion
from xlearn_core.common.db.models.content import (
    CheckpointStatus,
    ContentStatus,
    Course,
    Lesson,
    LessonType,
    Module,
    Topic,
    VideoCheckpoint,
)
from xlearn_core.common.db.models.core import Department, User
from xlearn_core.common.db.models.exam import Exam, ExamAttempt, ExamAttemptStatus, ExamStatus
from xlearn_core.common.db.models.learning import (
    AttemptOutcome,
    Certificate,
    CertificateStatus,
    Enrollment,
    EnrollmentStatus,
    EnrollmentType,
    LessonProgress,
    ProgressStatus,
    QuestionAttempt,
    QuizAttempt,
    QuizAttemptStatus,
)
from xlearn_core.common.departments import with_below
from xlearn_core.common.due import VIETNAM, today_in_vietnam
from xlearn_core.common.managed_courses import managed_course
from xlearn_core.modules.learning import certificate_admin
from xlearn_core.modules.reports.schemas import (
    CheckpointResult,
    ComplianceCounts,
    ComplianceReport,
    ComplianceRow,
    ComplianceState,
    ComplianceStats,
    CourseOverview,
    DepartmentRate,
    ExamAttemptLine,
    HardQuestion,
    LearnerCertificate,
    LearnerEnrollment,
    LearnerExam,
    LearnerInfo,
    LearnerReport,
    LessonLine,
    LessonRate,
    OverviewStats,
    QuizAttemptLine,
    ShortQuiz,
    TopicRate,
)
from xlearn_shared.problem import ProblemError

HARD_QUESTIONS = 10
EXPORT_LIMIT = 10_000


@dataclass(frozen=True)
class ReportFilter:
    """UC-21 step 3: department (with the ones below), how they joined, when they joined
    (Vietnam calendar days, both ends included)."""

    department_id: uuid.UUID | None = None
    type: EnrollmentType | None = None
    joined_from: date | None = None
    joined_to: date | None = None

    def as_audit(self) -> dict[str, str | None]:
        return {
            "departmentId": str(self.department_id) if self.department_id else None,
            "type": str(self.type) if self.type else None,
            "from": self.joined_from.isoformat() if self.joined_from else None,
            "to": self.joined_to.isoformat() if self.joined_to else None,
        }


def _start_of(day: date) -> datetime:
    return datetime.combine(day, time(), VIETNAM)


def _scope(course_id: uuid.UUID, flt: ReportFilter) -> list[ColumnElement[bool]]:
    """The learners a report counts: everyone not removed who matches the filter."""
    conditions: list[ColumnElement[bool]] = [
        Enrollment.course_id == course_id,
        Enrollment.status != EnrollmentStatus.REMOVED,
    ]
    if flt.department_id:
        conditions.append(User.department_id.in_(with_below(flt.department_id)))
    if flt.type:
        conditions.append(Enrollment.type == flt.type)
    if flt.joined_from:
        conditions.append(Enrollment.enrolled_at >= _start_of(flt.joined_from))
    if flt.joined_to:
        conditions.append(Enrollment.enrolled_at < _start_of(flt.joined_to + timedelta(days=1)))
    return conditions


def _learners(course_id: uuid.UUID, flt: ReportFilter) -> Subquery:
    return (
        select(Enrollment.id, Enrollment.user_id)
        .join(User, User.id == Enrollment.user_id)
        .where(*_scope(course_id, flt))
        .subquery("learners")
    )


def _pct(part: int | Decimal | None, whole: int | Decimal | None) -> float:
    return round(float(part or 0) * 100 / float(whole), 1) if whole else 0.0


def _published_lessons(course_id: uuid.UUID) -> Any:
    return (
        select(Lesson)
        .join(Module, Module.id == Lesson.module_id)
        .where(
            Lesson.course_id == course_id,
            Lesson.status == ContentStatus.PUBLISHED,
            Module.status == ContentStatus.PUBLISHED,
        )
        .order_by(Module.position, Lesson.position)
    )


def _validate(flt: ReportFilter) -> None:
    if flt.joined_from and flt.joined_to and flt.joined_from > flt.joined_to:
        raise ProblemError(
            400, "VALIDATION_FAILED", "Khoảng thời gian không hợp lệ", detail="from > to"
        )


# ── Overview ──────────────────────────────────────────────────────────────────────────────


async def overview(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, flt: ReportFilter
) -> CourseOverview:
    await managed_course(db, user, course_id)
    _validate(flt)
    learners = _learners(course_id, flt)
    counted = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(Enrollment.type == EnrollmentType.ASSIGNED),
                func.count().filter(Enrollment.type == EnrollmentType.SELF),
                func.count().filter(Enrollment.status == EnrollmentStatus.COMPLETED),
            )
            .select_from(learners)
            .join(Enrollment, Enrollment.id == learners.c.id)
        )
    ).one()
    total, assigned, self_enrolled, completed = (int(v) for v in counted)

    lessons = list(await db.scalars(_published_lessons(course_id)))
    quiz_avg, quiz_attempts = (
        await db.execute(
            select(
                func.avg(QuizAttempt.score * 10 / QuizAttempt.max_score),
                func.count(),
            )
            .join(learners, learners.c.id == QuizAttempt.enrollment_id)
            .where(QuizAttempt.status == QuizAttemptStatus.SUBMITTED, QuizAttempt.max_score > 0)
        )
    ).one()
    best = (
        select(ExamAttempt.user_id, func.bool_or(ExamAttempt.passed).label("passed"))
        .join(Exam, Exam.id == ExamAttempt.exam_id)
        .join(learners, learners.c.user_id == ExamAttempt.user_id)
        .where(Exam.course_id == course_id, ExamAttempt.status == ExamAttemptStatus.GRADED)
        .group_by(ExamAttempt.user_id)
        .subquery()
    )
    graded, passed = (
        await db.execute(select(func.count(), func.count().filter(best.c.passed)).select_from(best))
    ).one()

    return CourseOverview(
        stats=OverviewStats(
            learners=total,
            assigned=assigned,
            self_enrolled=self_enrolled,
            completed=completed,
            completed_pct=_pct(completed, total),
            quiz_average=round(float(quiz_avg), 1) if quiz_avg is not None else None,
            quiz_count=sum(1 for lesson in lessons if lesson.type == LessonType.QUIZ),
            quiz_attempts=int(quiz_attempts),
            exam_graded=int(graded),
            exam_passed_pct=_pct(passed, graded) if graded else None,
        ),
        lessons=await _lesson_rates(db, lessons, learners, total),
        topics=await _topic_rates(db, course_id, learners),
        questions=await _hard_questions(db, course_id, learners),
        warnings=await _short_quizzes(db, course_id),
        generated_at=datetime.now(UTC),
    )


async def _lesson_rates(
    db: AsyncSession, lessons: list[Lesson], learners: Subquery, total: int
) -> list[LessonRate]:
    done = dict(
        (
            await db.execute(
                select(LessonProgress.lesson_id, func.count())
                .join(learners, learners.c.id == LessonProgress.enrollment_id)
                .where(
                    LessonProgress.status == ProgressStatus.COMPLETED,
                    LessonProgress.lesson_id.in_([lesson.id for lesson in lessons]),
                )
                .group_by(LessonProgress.lesson_id)
            )
        ).all()
    )
    return [
        LessonRate(
            lesson_id=lesson.id,
            title=lesson.title,
            type=lesson.type,
            completed=done.get(lesson.id, 0),
            completed_pct=_pct(done.get(lesson.id, 0), total),
        )
        for lesson in lessons
    ]


def _course_answers(course_id: uuid.UUID, learners: Subquery) -> list[ColumnElement[bool]]:
    """Answers of the learners counted, to questions of this course's lessons."""
    return [
        QuestionAttempt.lesson_id.in_(select(Lesson.id).where(Lesson.course_id == course_id)),
        QuestionAttempt.user_id.in_(select(learners.c.user_id)),
    ]


async def _topic_rates(
    db: AsyncSession, course_id: uuid.UUID, learners: Subquery
) -> list[TopicRate]:
    """Quiz and in-video answers together (UC-21, D-19); skipped ones do not count."""
    rows = await db.execute(
        select(
            Topic.id,
            Topic.name,
            func.count(),
            func.count().filter(QuestionAttempt.is_correct.is_(True)),
        )
        .select_from(QuestionAttempt)
        .join(QuestionTopic, QuestionTopic.question_id == QuestionAttempt.question_id)
        .join(Topic, Topic.id == QuestionTopic.topic_id)
        .where(
            *_course_answers(course_id, learners),
            QuestionAttempt.outcome == AttemptOutcome.ANSWERED,
        )
        .group_by(Topic.id, Topic.name, Topic.position)
        .order_by(Topic.position, Topic.name)
    )
    return [
        TopicRate(topic_id=id_, name=name, answers=answers, correct_pct=_pct(correct, answers))
        for id_, name, answers, correct in rows
    ]


async def _hard_questions(
    db: AsyncSession, course_id: uuid.UUID, learners: Subquery
) -> list[HardQuestion]:
    answers = func.count()
    wrong = func.count().filter(
        QuestionAttempt.outcome == AttemptOutcome.ANSWERED, QuestionAttempt.is_correct.is_(False)
    )
    skipped = func.count().filter(QuestionAttempt.outcome == AttemptOutcome.SKIPPED)
    grouped = (
        select(
            QuestionAttempt.question_id,
            QuestionAttempt.lesson_id,
            QuestionAttempt.checkpoint_id,
            QuestionAttempt.source,
            answers.label("answers"),
            wrong.label("wrong"),
            skipped.label("skipped"),
        )
        .where(*_course_answers(course_id, learners))
        .group_by(
            QuestionAttempt.question_id,
            QuestionAttempt.lesson_id,
            QuestionAttempt.checkpoint_id,
            QuestionAttempt.source,
        )
        .subquery()
    )
    worst = func.greatest(grouped.c.wrong, grouped.c.skipped)
    rows = await db.execute(
        select(grouped, QuestionVersion.stem, Lesson.title, VideoCheckpoint.at_ms)
        .join(Question, Question.id == grouped.c.question_id)
        .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
        .join(Lesson, Lesson.id == grouped.c.lesson_id)
        .outerjoin(VideoCheckpoint, VideoCheckpoint.id == grouped.c.checkpoint_id)
        .where(worst > 0)
        .order_by(
            (worst * 1.0 / grouped.c.answers).desc(),
            grouped.c.answers.desc(),
            grouped.c.question_id,
        )
        .limit(HARD_QUESTIONS)
    )
    return [
        HardQuestion(
            question_id=r.question_id,
            stem=r.stem,
            source=r.source,
            lesson_id=r.lesson_id,
            lesson_title=r.title,
            at_ms=r.at_ms,
            answers=r.answers,
            wrong_pct=_pct(r.wrong, r.answers),
            skipped_pct=_pct(r.skipped, r.answers),
        )
        for r in rows
    ]


async def _short_quizzes(db: AsyncSession, course_id: uuid.UUID) -> list[ShortQuiz]:
    rows = await db.execute(
        select(Lesson.id, Lesson.title, func.count())
        .join(QuizAttempt, QuizAttempt.lesson_id == Lesson.id)
        .where(Lesson.course_id == course_id, QuizAttempt.missing_slots > 0)
        .group_by(Lesson.id, Lesson.title)
        .order_by(Lesson.title)
    )
    return [ShortQuiz(lesson_id=id_, title=title, attempts=n) for id_, title, n in rows]


# ── Compliance (UC-21 2a) ─────────────────────────────────────────────────────────────────


def _assigned(course_id: uuid.UUID, flt: ReportFilter) -> list[ColumnElement[bool]]:
    """Only assigned learners; the "how they joined" filter does not apply."""
    return [
        *_scope(course_id, ReportFilter(flt.department_id, None, flt.joined_from, flt.joined_to)),
        Enrollment.type == EnrollmentType.ASSIGNED,
    ]


def _state_of(state: ComplianceState, today: date) -> ColumnElement[bool]:
    active = Enrollment.status == EnrollmentStatus.ACTIVE
    return {
        ComplianceState.OVERDUE: and_(active, Enrollment.due_date < today),
        ComplianceState.NOT_COMPLETED: active,
        ComplianceState.COMPLETED: Enrollment.status == EnrollmentStatus.COMPLETED,
    }[state]


async def compliance(
    db: AsyncSession,
    user: CurrentUser,
    course_id: uuid.UUID,
    flt: ReportFilter,
    state: ComplianceState,
    *,
    page: int,
    page_size: int,
) -> ComplianceReport:
    await managed_course(db, user, course_id)
    _validate(flt)
    today = today_in_vietnam()
    base = _assigned(course_id, flt)
    active = Enrollment.status == EnrollmentStatus.ACTIVE
    row = (
        await db.execute(
            select(
                func.count(),
                func.count(Enrollment.due_date),
                func.count().filter(Enrollment.status == EnrollmentStatus.COMPLETED),
                func.count().filter(_state_of(ComplianceState.OVERDUE, today)),
                func.count().filter(active),
                func.min(Enrollment.due_date).filter(active, Enrollment.due_date >= today),
            )
            .select_from(Enrollment)
            .join(User, User.id == Enrollment.user_id)
            .where(*base)
        )
    ).one()
    assigned, with_due, completed, overdue, not_completed, nearest = row
    departments = await db.execute(
        select(
            Department.id,
            Department.name,
            func.count(),
            func.count().filter(Enrollment.status == EnrollmentStatus.COMPLETED),
        )
        .select_from(Enrollment)
        .join(User, User.id == Enrollment.user_id)
        .outerjoin(Department, Department.id == User.department_id)
        .where(*base)
        .group_by(Department.id, Department.name)
    )
    rates = sorted(
        (
            DepartmentRate(department_id=d_id, name=name, assigned=n, completed_pct=_pct(done, n))
            for d_id, name, n, done in departments
        ),
        key=lambda r: (-r.completed_pct, r.name or "~"),
    )
    orders: dict[ComplianceState, list[Any]] = {
        ComplianceState.OVERDUE: [Enrollment.due_date.asc(), User.full_name],
        ComplianceState.NOT_COMPLETED: [Enrollment.due_date.asc().nulls_last(), User.full_name],
        ComplianceState.COMPLETED: [Enrollment.completed_at.desc(), User.full_name],
    }
    order = orders[state]
    rows = await db.execute(
        select(Enrollment, User, Department.name)
        .join(User, User.id == Enrollment.user_id)
        .outerjoin(Department, Department.id == User.department_id)
        .where(*base, _state_of(state, today))
        .order_by(*order, Enrollment.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    counts = ComplianceCounts(overdue=overdue, not_completed=not_completed, completed=completed)
    return ComplianceReport(
        stats=ComplianceStats(
            assigned=assigned,
            with_due=with_due,
            without_due=assigned - with_due,
            completed=completed,
            on_track=not_completed - overdue,
            overdue=overdue,
            nearest_due=nearest,
        ),
        departments=rates,
        counts=counts,
        items=[
            ComplianceRow(
                enrollment_id=e.id,
                user_id=u.id,
                full_name=u.full_name,
                email=u.email,
                department_name=department,
                due_date=e.due_date,
                overdue_days=_overdue_days(e, today),
                progress_pct=float(e.progress_pct),
                completed_at=e.completed_at,
            )
            for e, u, department in rows
        ],
        total_count={
            ComplianceState.OVERDUE: counts.overdue,
            ComplianceState.NOT_COMPLETED: counts.not_completed,
            ComplianceState.COMPLETED: counts.completed,
        }[state],
        generated_at=datetime.now(UTC),
    )


def _overdue_days(enrollment: Enrollment, today: date) -> int | None:
    if (
        enrollment.status != EnrollmentStatus.ACTIVE
        or enrollment.due_date is None
        or enrollment.due_date >= today
    ):
        return None
    return (today - enrollment.due_date).days


# ── One learner (UC-21 step 4) ────────────────────────────────────────────────────────────


async def learner(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, user_id: uuid.UUID
) -> LearnerReport:
    """Removed learners too: what they did stays."""
    await managed_course(db, user, course_id)
    found = (
        await db.execute(
            select(Enrollment, User, Department.name)
            .join(User, User.id == Enrollment.user_id)
            .outerjoin(Department, Department.id == User.department_id)
            .where(Enrollment.course_id == course_id, Enrollment.user_id == user_id)
        )
    ).first()
    if found is None:
        raise ProblemError(404, "NOT_FOUND", "Người này không học khóa này")
    enrollment, person, department = found
    today = today_in_vietnam()
    lessons = list(await db.scalars(_published_lessons(course_id)))
    ids = [lesson.id for lesson in lessons]
    progress = {
        p.lesson_id: p
        for p in await db.scalars(
            select(LessonProgress).where(
                LessonProgress.user_id == user_id, LessonProgress.lesson_id.in_(ids)
            )
        )
    }
    attempts: dict[uuid.UUID, list[QuizAttempt]] = defaultdict(list)
    for attempt in await db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.enrollment_id == enrollment.id)
        .order_by(QuizAttempt.attempt_no)
    ):
        attempts[attempt.lesson_id].append(attempt)
    checkpoints = dict(
        (
            await db.execute(
                select(VideoCheckpoint.lesson_id, func.count())
                .where(
                    VideoCheckpoint.lesson_id.in_(ids),
                    VideoCheckpoint.status == CheckpointStatus.ACTIVE,
                )
                .group_by(VideoCheckpoint.lesson_id)
            )
        ).all()
    )
    right = dict(
        (
            await db.execute(
                select(
                    QuestionAttempt.lesson_id, func.count(distinct(QuestionAttempt.checkpoint_id))
                )
                .join(VideoCheckpoint, VideoCheckpoint.id == QuestionAttempt.checkpoint_id)
                .where(
                    QuestionAttempt.user_id == user_id,
                    QuestionAttempt.lesson_id.in_(ids),
                    QuestionAttempt.is_correct.is_(True),
                    VideoCheckpoint.status == CheckpointStatus.ACTIVE,
                )
                .group_by(QuestionAttempt.lesson_id)
            )
        ).all()
    )
    lines = []
    for lesson in lessons:
        p = progress.get(lesson.id)
        lines.append(
            LessonLine(
                lesson_id=lesson.id,
                title=lesson.title,
                type=lesson.type,
                is_required=lesson.is_required,
                status=p.status if p else ProgressStatus.NOT_STARTED,
                completed_at=p.completed_at if p else None,
                last_at=p.updated_at if p else None,
                checkpoints=CheckpointResult(
                    correct=right.get(lesson.id, 0), total=checkpoints[lesson.id]
                )
                if checkpoints.get(lesson.id)
                else None,
                quiz_attempts=[
                    QuizAttemptLine(
                        attempt_no=a.attempt_no,
                        status=a.status,
                        score=float(a.score) if a.score is not None else None,
                        max_score=float(a.max_score),
                        passed=a.passed,
                    )
                    for a in attempts.get(lesson.id, [])
                ],
            )
        )
    required = [line for line in lines if line.is_required]
    return LearnerReport(
        learner=LearnerInfo(
            user_id=person.id,
            full_name=person.full_name,
            email=person.email,
            employee_code=person.employee_code,
            department_name=department,
        ),
        enrollment=LearnerEnrollment(
            enrollment_id=enrollment.id,
            type=enrollment.type,
            status=enrollment.status,
            enrolled_at=enrollment.enrolled_at,
            due_date=enrollment.due_date,
            overdue_days=_overdue_days(enrollment, today),
            completed_at=enrollment.completed_at,
            progress_pct=float(enrollment.progress_pct),
            required_done=sum(1 for line in required if line.status == ProgressStatus.COMPLETED),
            required_total=len(required),
        ),
        quiz_average=_best_average(attempts.values()),
        lessons=lines,
        exams=await _exams_of(db, course_id, user_id),
        certificates=await _certificates_of(db, user, course_id, user_id),
    )


async def _certificates_of(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, user_id: uuid.UUID
) -> list[LearnerCertificate]:
    """The learner's certificates of the course and of its exams, revoked ones too."""
    now = datetime.now(UTC)
    certs = await db.scalars(
        select(Certificate)
        .where(
            Certificate.user_id == user_id,
            or_(
                Certificate.course_id == course_id,
                Certificate.exam_id.in_(select(Exam.id).where(Exam.course_id == course_id)),
            ),
        )
        .order_by(Certificate.issued_at.desc(), Certificate.id.desc())
    )
    lines = []
    for cert in certs:
        revoked = cert.status == CertificateStatus.REVOKED
        lines.append(
            LearnerCertificate(
                id=cert.id,
                title=cert.title,
                from_exam=cert.exam_id is not None,
                issued_at=cert.issued_at,
                expires_at=cert.expires_at,
                state="REVOKED" if revoked else state_of(cert.expires_at, now).value,
                revoked_reason=cert.revoked_reason,
                can_manage=not revoked and await certificate_admin.may_manage(db, user, cert),
            )
        )
    return lines


def _best_average(per_quiz: Any) -> float | None:
    """The best submitted attempt of each quiz, out of 10, averaged."""
    best = [
        max(float(a.score) * 10 / float(a.max_score) for a in submitted)
        for attempts in per_quiz
        if (
            submitted := [
                a
                for a in attempts
                if a.status == QuizAttemptStatus.SUBMITTED and a.score is not None and a.max_score
            ]
        )
    ]
    return round(sum(best) / len(best), 1) if best else None


async def _exams_of(
    db: AsyncSession, course_id: uuid.UUID, user_id: uuid.UUID
) -> list[LearnerExam]:
    """Exams of the course the learner attempted; scores shown whether published or not."""
    rows = await db.execute(
        select(Exam.id, Exam.title, ExamAttempt)
        .join(ExamAttempt, ExamAttempt.exam_id == Exam.id)
        .where(Exam.course_id == course_id, ExamAttempt.user_id == user_id)
        .order_by(Exam.title, Exam.id, ExamAttempt.attempt_no)
    )
    exams: dict[uuid.UUID, LearnerExam] = {}
    for exam_id, title, a in rows:
        exams.setdefault(exam_id, LearnerExam(exam_id=exam_id, title=title, attempts=[]))
        exams[exam_id].attempts.append(
            ExamAttemptLine(
                attempt_id=a.id,
                attempt_no=a.attempt_no,
                status=a.status,
                submitted_at=a.submitted_at,
                score=float(a.score) if a.score is not None else None,
                max_score=float(a.max_score) if a.max_score is not None else None,
                passed=a.passed,
            )
        )
    return list(exams.values())


# ── Excel (UC-21 step 5) ──────────────────────────────────────────────────────────────────

_TYPE = {EnrollmentType.SELF: "Tự đăng ký", EnrollmentType.ASSIGNED: "Được chỉ định"}
_STATUS = {EnrollmentStatus.ACTIVE: "Đang học", EnrollmentStatus.COMPLETED: "Hoàn thành"}
_LESSON = {
    LessonType.TEXT: "Văn bản",
    LessonType.VIDEO: "Video",
    LessonType.SLIDES: "Slide",
    LessonType.QUIZ: "Quiz",
}


async def export(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, flt: ReportFilter
) -> tuple[bytes, str]:
    """The overview and every learner counted, as a workbook; audited (personal data)."""
    report = await overview(db, user, course_id, flt)
    course = await db.get(Course, course_id)
    assert course is not None
    today = today_in_vietnam()
    learners = _learners(course_id, flt)
    quiz = (
        select(
            QuizAttempt.enrollment_id,
            func.avg(QuizAttempt.score * 10 / QuizAttempt.max_score).label("average"),
        )
        .where(QuizAttempt.status == QuizAttemptStatus.SUBMITTED, QuizAttempt.max_score > 0)
        .group_by(QuizAttempt.enrollment_id)
        .subquery()
    )
    exam = (
        select(
            ExamAttempt.user_id,
            func.max(ExamAttempt.score * 100 / ExamAttempt.max_score).label("best"),
            func.bool_or(ExamAttempt.passed).label("passed"),
        )
        .join(Exam, Exam.id == ExamAttempt.exam_id)
        .where(
            Exam.course_id == course_id,
            Exam.status != ExamStatus.DRAFT,
            ExamAttempt.status == ExamAttemptStatus.GRADED,
            ExamAttempt.max_score > 0,
        )
        .group_by(ExamAttempt.user_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(Enrollment, User, Department.name, quiz.c.average, exam.c.best, exam.c.passed)
            .join(learners, learners.c.id == Enrollment.id)
            .join(User, User.id == Enrollment.user_id)
            .outerjoin(Department, Department.id == User.department_id)
            .outerjoin(quiz, quiz.c.enrollment_id == Enrollment.id)
            .outerjoin(exam, exam.c.user_id == Enrollment.user_id)
            .order_by(User.full_name, Enrollment.id)
            .limit(EXPORT_LIMIT)
        )
    ).all()

    def number(value: Decimal | None) -> float | None:
        return round(float(value), 1) if value is not None else None

    content = xlsx.workbook(
        [
            xlsx.Sheet(
                "Người học",
                [
                    "Họ và tên",
                    "Email",
                    "Mã nhân viên",
                    "Phòng ban",
                    "Loại",
                    "Trạng thái",
                    "Tham gia lúc",
                    "Hạn hoàn thành",
                    "Số ngày quá hạn",
                    "Tiến độ (%)",
                    "Hoàn thành lúc",
                    "Điểm quiz TB (/10)",
                    "Điểm thi cao nhất (%)",
                    "Đạt kỳ thi",
                ],
                [
                    [
                        u.full_name,
                        u.email,
                        u.employee_code,
                        department,
                        _TYPE[e.type],
                        _STATUS.get(e.status, str(e.status)),
                        e.enrolled_at,
                        e.due_date,
                        _overdue_days(e, today),
                        e.progress_pct,
                        e.completed_at,
                        number(average),
                        number(best),
                        None if passed is None else ("Đạt" if passed else "Chưa đạt"),
                    ]
                    for e, u, department, average, best, passed in rows
                ],
                widths=[28, 32, 14, 24, 16, 12, 18, 16, 10, 12, 18, 14, 16, 12],
            ),
            xlsx.Sheet(
                "Theo bài",
                ["Bài học", "Loại", "Số người hoàn thành", "Tỉ lệ hoàn thành (%)"],
                [[r.title, _LESSON[r.type], r.completed, r.completed_pct] for r in report.lessons],
                widths=[48, 12, 18, 18],
            ),
            xlsx.Sheet(
                "Theo topic",
                ["Topic", "Số câu trả lời", "Tỉ lệ đúng (%)"],
                [[t.name, t.answers, t.correct_pct] for t in report.topics],
                widths=[40, 16, 14],
            ),
        ]
    )
    audit.record(
        db,
        user.user_id,
        "report.export",
        "course",
        course_id,
        after={"kind": "course", "rows": len(rows), "filter": flt.as_audit()},
    )
    await db.commit()
    return content, f"bao-cao-{course.code or course.slug}"
