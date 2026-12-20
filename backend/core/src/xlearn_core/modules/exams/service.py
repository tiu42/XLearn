"""My exams (UC-09) and the detail of one (UC-10). Exams never call AI (NFR-AI-08)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.exam import ExamAttempt, ExamAttemptStatus
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.modules.exams import repository
from xlearn_core.modules.exams.repository import MyExamsFilter
from xlearn_core.modules.exams.schemas import (
    ExamLearnerView,
    ExamStart,
    ExamStartAction,
    ExamStartBlockedReason,
    ExamState,
    ExamStateCounts,
    MyExamAttempt,
    MyExamRow,
    MyExamsPage,
)
from xlearn_core.modules.exams.seb import SebRequest, seb_verified
from xlearn_shared.problem import ProblemError


async def list_my_exams(
    db: AsyncSession,
    user_id: uuid.UUID,
    flt: MyExamsFilter,
    *,
    cursor: str | None,
    limit: int,
) -> MyExamsPage:
    rows, counts = await repository.list_my_exams(
        db,
        user_id,
        flt,
        now=datetime.now(UTC),
        cursor=Cursor.decode(cursor) if cursor else None,
        limit=limit + 1,  # one extra row tells whether there is a next page
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    total = sum(counts.values())
    return MyExamsPage(
        items=[
            MyExamRow(
                id=r.exam.id,
                title=r.exam.title,
                course_code=r.course_code,
                state=r.state,
                open_at=r.exam.open_at,
                close_at=r.exam.close_at,
                duration_minutes=r.exam.duration_minutes + r.extra_minutes,
                question_count=r.question_count,
                max_attempts=r.exam.max_attempts + r.extra_attempts,
                attempts_used=r.attempts_used,
            )
            for r in rows
        ],
        page=PageInfo(
            next_cursor=rows[-1].cursor.encode() if has_more else None, has_more=has_more
        ),
        total_count=counts.get(flt.state, 0) if flt.state else total,
        counts=ExamStateCounts(
            all=total,
            upcoming=counts.get(ExamState.UPCOMING, 0),
            ongoing=counts.get(ExamState.ONGOING, 0),
            ended=counts.get(ExamState.ENDED, 0),
        ),
    )


def _start(
    state: ExamState, active: ExamAttempt | None, attempts_used: int, max_attempts: int
) -> ExamStart:
    """The way in, first reason first: closed, not open yet, an attempt to go back to, no
    attempt left (UC-10 3, 3a)."""
    if state == ExamState.ENDED:
        return ExamStart(action=ExamStartAction.BLOCKED, reason=ExamStartBlockedReason.CLOSED)
    if state == ExamState.UPCOMING:
        return ExamStart(action=ExamStartAction.BLOCKED, reason=ExamStartBlockedReason.NOT_OPEN)
    if active:
        return ExamStart(action=ExamStartAction.RESUME, reason=None)
    if attempts_used >= max_attempts:
        return ExamStart(
            action=ExamStartAction.BLOCKED, reason=ExamStartBlockedReason.NO_ATTEMPTS_LEFT
        )
    return ExamStart(action=ExamStartAction.START, reason=None)


async def get_exam(
    db: AsyncSession, exam_id: uuid.UUID, user_id: uuid.UUID, seb: SebRequest
) -> ExamLearnerView:
    """UC-10. An exam the user is not a candidate of answers 404, like one that does not
    exist. One that needs SEB, opened elsewhere, answers 403 SEB_REQUIRED with its title
    only (UC-10 3b)."""
    now = datetime.now(UTC)
    found = await repository.get_my_exam(db, exam_id, user_id, now=now)
    if found is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy kỳ thi")
    exam = found.exam
    if not seb_verified(exam, seb):
        raise ProblemError(
            403,
            "SEB_REQUIRED",
            "Kỳ thi này chỉ làm được bằng Safe Exam Browser",
            extensions={"examTitle": exam.title},
        )

    attempts = await repository.my_attempts(db, exam.id, user_id)
    published = exam.results_published_at is not None and exam.results_published_at <= now
    active = next((a for a in attempts if a.status == ExamAttemptStatus.IN_PROGRESS), None)
    max_attempts = exam.max_attempts + found.extra_attempts
    return ExamLearnerView(
        id=exam.id,
        title=exam.title,
        description=exam.description,
        state=found.state,
        course_code=found.course_code,
        course_title=found.course_title,
        open_at=exam.open_at,
        close_at=exam.close_at,
        duration_minutes=exam.duration_minutes + found.extra_minutes,
        question_count=found.question_count,
        max_attempts=max_attempts,
        attempts_used=len(attempts),
        require_seb=exam.require_seb,
        start=_start(found.state, active, len(attempts), max_attempts),
        active_attempt_id=active.id if active else None,
        results_published=published,
        my_attempts=[_attempt(a, published) for a in attempts],
        server_now=now,
    )


def _attempt(attempt: ExamAttempt, published: bool) -> MyExamAttempt:
    # A PENDING_GRADING attempt has no final score yet (UC-12 2a).
    shown = published and attempt.status in (ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.GRADED)
    return MyExamAttempt(
        id=attempt.id,
        attempt_no=attempt.attempt_no,
        status=attempt.status,
        started_at=attempt.started_at,
        submitted_at=attempt.submitted_at,
        score=float(attempt.score) if shown and attempt.score is not None else None,
        max_score=float(attempt.max_score) if shown and attempt.max_score is not None else None,
        passed=attempt.passed if shown else None,
    )
