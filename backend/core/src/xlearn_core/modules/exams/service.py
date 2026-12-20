"""My exams (UC-09), the detail of one (UC-10) and taking it (UC-11). Exams never call AI
(NFR-AI-08)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.exam import Exam, ExamAttempt, ExamAttemptStatus
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.modules.exams import attempts, exam_lock, repository, results
from xlearn_core.modules.exams.repository import MyExamsFilter, PaperRow
from xlearn_core.modules.exams.schemas import (
    ExamAnswerInput,
    ExamAnswerSaved,
    ExamAttemptQuestion,
    ExamAttemptResult,
    ExamAttemptView,
    ExamLearnerView,
    ExamResponse,
    ExamResult,
    ExamStart,
    ExamStartAction,
    ExamStartBlockedReason,
    ExamState,
    ExamStateCounts,
    MyExamAttempt,
    MyExamRow,
    MyExamsPage,
)
from xlearn_core.modules.exams.seb import SebRequest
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
    db: AsyncSession, redis: Redis, exam_id: uuid.UUID, user_id: uuid.UUID, seb: SebRequest
) -> ExamLearnerView:
    """UC-10. An exam the user is not a candidate of answers 404, like one that does not
    exist. One that needs SEB, opened elsewhere, answers 403 SEB_REQUIRED with its title
    only (UC-10 3b)."""
    now = datetime.now(UTC)
    found = await repository.get_my_exam(db, exam_id, user_id, now=now)
    if found is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy kỳ thi")
    exam = found.exam
    attempts.check_seb(exam, seb)

    mine = await repository.my_attempts(db, exam.id, user_id)
    active = next((a for a in mine if a.status == ExamAttemptStatus.IN_PROGRESS), None)
    if active and now >= exam_lock.deadline(active, exam):
        await attempts.open_attempt(db, user_id, active.id, seb, now, lock=True)
        await db.commit()
        await exam_lock.refresh(db, redis, user_id, now)
        active = None
    published = results.results_published(exam, now)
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
        attempts_used=len(mine),
        require_seb=exam.require_seb,
        start=_start(found.state, active, len(mine), max_attempts),
        active_attempt_id=active.id if active else None,
        results_published=published,
        my_attempts=[_attempt(a, published) for a in mine],
        server_now=now,
    )


def _attempt(attempt: ExamAttempt, published: bool) -> MyExamAttempt:
    shown = results.score_shown(attempt, published)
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


# ---------- Taking an exam (UC-11)


async def start_attempt(
    db: AsyncSession,
    redis: Redis,
    user_id: uuid.UUID,
    exam_id: uuid.UUID,
    seb: SebRequest,
    client_ip: str | None,
) -> tuple[ExamAttemptView, bool]:
    try:
        attempt, found, created = await attempts.start(db, user_id, exam_id, seb, client_ip)
    except ProblemError:
        await db.commit()  # keeps an attempt that expired on the way
        await exam_lock.refresh(db, redis, user_id, attempts.now_utc())
        raise
    await db.commit()
    now = attempts.now_utc()
    await exam_lock.refresh(db, redis, user_id, now)
    return await _attempt_view(db, attempt, found.exam, found.course_title, now), created


async def get_attempt(
    db: AsyncSession, redis: Redis, user_id: uuid.UUID, attempt_id: uuid.UUID, seb: SebRequest
) -> ExamAttemptView:
    now = attempts.now_utc()
    opened = await attempts.open_attempt(db, user_id, attempt_id, seb, now)
    await db.commit()
    if opened.attempt.status != ExamAttemptStatus.IN_PROGRESS:
        await exam_lock.refresh(db, redis, user_id, now)
    course_title = await repository.course_title(db, opened.exam.course_id)
    return await _attempt_view(db, opened.attempt, opened.exam, course_title, now)


async def save_answer(
    db: AsyncSession,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    position: int,
    answer: ExamAnswerInput,
    seb: SebRequest,
) -> ExamAnswerSaved:
    saved_at = await attempts.save_answer(db, user_id, attempt_id, position, answer, seb)
    await db.commit()
    return ExamAnswerSaved(position=position, saved_at=saved_at)


async def submit_attempt(
    db: AsyncSession, redis: Redis, user_id: uuid.UUID, attempt_id: uuid.UUID, seb: SebRequest
) -> ExamResult:
    opened = await attempts.submit_by_learner(db, user_id, attempt_id, seb)
    await db.commit()
    now = attempts.now_utc()
    await exam_lock.refresh(db, redis, user_id, now)
    attempt = opened.attempt
    shown = results.score_shown(attempt, results.results_published(opened.exam, now))
    return ExamResult(
        attempt_id=attempt.id,
        exam_id=attempt.exam_id,
        status=attempt.status,
        submitted_at=attempt.submitted_at,
        auto_submitted=attempt.auto_submitted,
        score=float(attempt.score) if shown and attempt.score is not None else None,
        max_score=float(attempt.max_score) if shown and attempt.max_score is not None else None,
        passed=attempt.passed if shown else None,
    )


async def _attempt_view(
    db: AsyncSession, attempt: ExamAttempt, exam: Exam, course_title: str | None, now: datetime
) -> ExamAttemptView:
    taking = attempt.status == ExamAttemptStatus.IN_PROGRESS
    rows = await repository.list_paper(db, attempt.id) if taking else []
    return ExamAttemptView(
        id=attempt.id,
        exam_id=exam.id,
        exam_title=exam.title,
        course_title=course_title,
        attempt_no=attempt.attempt_no,
        status=attempt.status,
        started_at=attempt.started_at,
        deadline_at=exam_lock.deadline(attempt, exam),
        server_now=now,
        last_saved_at=await repository.last_saved_at(db, attempt.id),
        require_seb=exam.require_seb,
        questions=[_paper_question(row) for row in rows],
    )


def _paper_question(row: PaperRow) -> ExamAttemptQuestion:
    response: dict[str, Any] | None = row.answer.response if row.answer else None
    return ExamAttemptQuestion(
        position=row.question.position,
        points=float(row.question.points),
        question=results.exam_question(row),
        response=ExamResponse.model_validate(response) if response else None,
        flagged=row.answer.flagged if row.answer else False,
    )


# ---------- Results and review (UC-12)


async def review_attempt(
    db: AsyncSession, redis: Redis, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> ExamAttemptResult:
    """SCR-L12. No SEB needed: the attempt is over. One still in progress answers 409
    ATTEMPT_IN_PROGRESS, unless its time is up: then it is submitted first (UC-11 4a)."""
    now = attempts.now_utc()
    opened = await attempts.open_attempt(db, user_id, attempt_id, None, now)
    await db.commit()
    attempt, exam = opened.attempt, opened.exam
    if attempt.status == ExamAttemptStatus.IN_PROGRESS:
        raise ProblemError(409, "ATTEMPT_IN_PROGRESS", "Lượt làm chưa nộp")
    await exam_lock.refresh(db, redis, user_id, now)  # in case it expired just now

    found = await repository.get_my_exam(db, exam.id, user_id, now=now)
    if found is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy lượt làm")
    mine = await repository.my_attempts(db, exam.id, user_id)
    taking = [
        a for a, e in await repository.in_progress(db, user_id) if exam_lock.deadline(a, e) > now
    ]
    published = results.results_published(exam, now)
    reason, available_at = results.review_blocked(exam, attempt, now, taking=bool(taking))
    available = reason is None
    rows = await repository.list_paper(db, attempt.id)
    return ExamAttemptResult(
        attempt=results.attempt_row(attempt, published),
        exam_id=exam.id,
        exam_title=exam.title,
        results_published=published,
        attempts_used=len(mine),
        max_attempts=exam.max_attempts + found.extra_attempts,
        correct_count=sum(bool(row.answer and row.answer.is_correct) for row in rows)
        if available and exam.review_show_correctness
        else None,
        question_count=len(rows),
        review_available=available,
        review_blocked_reason=reason,
        review_available_at=available_at,
        questions=results.review_questions(exam, rows) if available else None,
    )
