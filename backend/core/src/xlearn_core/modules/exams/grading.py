"""The attempts at an exam, grading by hand, publishing the results, and extra attempts or time
for one candidate (UC-20 steps 6, 6a, 6d). No AI anywhere (NFR-AI-08)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, certificates, lesson_completion, question_grading
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.exam import (
    Exam,
    ExamAttempt,
    ExamAttemptStatus,
    ExamGradingMethod,
    ExamOverride,
    ExamStatus,
)
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.modules.exams import attempts, exam_lock, results
from xlearn_core.modules.exams import authoring_repository as repository
from xlearn_core.modules.exams.authoring import commit, managed, now_utc, person_out, save
from xlearn_core.modules.exams.authoring_repository import CandidateFilter, CandidateRow
from xlearn_core.modules.exams.authoring_schemas import (
    AuthoringExam,
    CandidateCounts,
    CandidateState,
    ExamAttemptStats,
    ExamAttemptSummary,
    ExamCandidateRow,
    ExamCandidatesPage,
    ExamOverrideInput,
    GradeInput,
    GradingAttempt,
    GradingQuestion,
)
from xlearn_core.modules.exams.repository import PaperRow, list_paper
from xlearn_core.modules.exams.schemas import ExamResponse
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError


def _float(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


async def _submit_due(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam: Exam, now: datetime
) -> None:
    """Attempts whose time is up are submitted before anyone looks at them (UC-11 4a). Holds the
    exam only when there is one."""
    if not any(
        now >= exam_lock.deadline(attempt, exam)
        for mine in (await repository.attempts_of(db, exam.id)).values()
        for attempt in mine
        if attempt.status == ExamAttemptStatus.IN_PROGRESS
    ):
        return
    exam = await managed(db, user, exam.id, lock=True)
    affected = await attempts.submit_due(db, exam, now)
    await db.commit()
    for user_id in affected:
        await exam_lock.refresh(db, redis, user_id, now)


# ---------- Reading


def _summary(attempt: ExamAttempt) -> ExamAttemptSummary:
    """The instructor sees the scores whether they are published or not."""
    return ExamAttemptSummary(
        id=attempt.id,
        attempt_no=attempt.attempt_no,
        status=attempt.status,
        started_at=attempt.started_at,
        submitted_at=attempt.submitted_at,
        auto_submitted=attempt.auto_submitted,
        score=_float(attempt.score),
        max_score=_float(attempt.max_score),
        passed=attempt.passed,
    )


def counted(exam: Exam, mine: Sequence[ExamAttempt]) -> ExamAttempt | None:
    """The attempt that makes the candidate's result, by the grading method: the best graded one,
    or the last one submitted, which has no result while it waits for a grade."""
    submitted = [a for a in mine if a.status != ExamAttemptStatus.IN_PROGRESS]
    if exam.grading_method == ExamGradingMethod.LAST:
        submitted = submitted[-1:]
    graded = [a for a in submitted if a.status == ExamAttemptStatus.GRADED]
    # max keeps the first of equals; attempts can be worth different totals.
    return max(graded, key=_ratio, default=None)


def _ratio(attempt: ExamAttempt) -> Decimal:
    return (attempt.score or Decimal(0)) / attempt.max_score if attempt.max_score else Decimal(0)


def _row(exam: Exam, row: CandidateRow, mine: Sequence[ExamAttempt]) -> ExamCandidateRow:
    result, override = counted(exam, mine), row.override
    extra = override.extra_attempts if override else 0
    return ExamCandidateRow(
        user=person_out(row.user, row.department),
        state=row.state,
        max_attempts=exam.max_attempts + extra,
        extra_attempts=extra,
        extra_minutes=override.extra_minutes if override else 0,
        override_reason=override.reason if override else None,
        score=_float(result.score) if result else None,
        max_score=_float(result.max_score) if result else None,
        passed=result.passed if result else None,
        attempts=[_summary(a) for a in mine],
        attempt=next((_summary(a) for a in mine if a.id == row.attempt_id), None),
    )


async def list_candidates(
    db: AsyncSession,
    redis: Redis,
    user: CurrentUser,
    exam_id: uuid.UUID,
    flt: CandidateFilter,
    *,
    cursor: str | None,
    limit: int,
) -> ExamCandidatesPage:
    exam = await managed(db, user, exam_id)
    await _submit_due(db, redis, user, exam, now_utc())
    rows, counts = await repository.list_candidates(
        db, exam.id, flt, cursor=Cursor.decode(cursor) if cursor else None, limit=limit + 1
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    everyone = await repository.attempts_of(db, exam.id)
    total = sum(counts.values())
    return ExamCandidatesPage(
        items=[_row(exam, row, everyone.get(row.user.id, [])) for row in rows],
        page=PageInfo(
            next_cursor=rows[-1].cursor.encode() if has_more else None, has_more=has_more
        ),
        total_count=counts.get(flt.state, 0) if flt.state else total,
        counts=CandidateCounts(
            all=total,
            pending_grading=counts.get(CandidateState.PENDING_GRADING, 0),
            in_progress=counts.get(CandidateState.IN_PROGRESS, 0),
            graded=counts.get(CandidateState.GRADED, 0),
            not_started=counts.get(CandidateState.NOT_STARTED, 0),
        ),
        stats=_stats(exam, list(everyone.values()), await repository.waiting_answers(db, exam.id)),
        first_pending_attempt_id=await repository.next_pending(db, exam.id),
    )


def _stats(exam: Exam, everyone: list[list[ExamAttempt]], waiting: int) -> ExamAttemptStats:
    graded = [attempt for mine in everyone if (attempt := counted(exam, mine))]
    return ExamAttemptStats(
        submitted_count=sum(
            any(a.status != ExamAttemptStatus.IN_PROGRESS for a in mine) for mine in everyone
        ),
        pending_answer_count=waiting,
        average_pct=round(float(sum(map(_ratio, graded)) * 100 / len(graded)), 1)
        if graded
        else None,
        passed_pct=round(100 * sum(bool(a.passed) for a in graded) / len(graded), 1)
        if graded
        else None,
    )


async def _managed_attempt(
    db: AsyncSession, user: CurrentUser, attempt_id: uuid.UUID, *, lock: bool = False
) -> tuple[Exam, ExamAttempt]:
    """404 for an attempt at an exam the user does not manage; 409 while it is in progress. The
    exam is held before the attempt, as everywhere."""
    missing = ProblemError(404, "NOT_FOUND", "Không tìm thấy lượt làm")
    exam_id = await repository.exam_of_attempt(db, attempt_id)
    exam = await repository.find_exam(db, user, exam_id, lock=lock) if exam_id else None
    if exam is None:
        raise missing
    attempt = await repository.read_attempt(db, attempt_id, lock=lock)
    if attempt is None:
        raise missing
    if attempt.status == ExamAttemptStatus.IN_PROGRESS:
        raise ProblemError(409, "ATTEMPT_IN_PROGRESS", "Lượt làm chưa nộp")
    return exam, attempt


def _waiting(row: PaperRow) -> bool:
    return row.answer is not None and _score(row) is None


def _score(row: PaperRow) -> Decimal | None:
    if row.answer is None:
        return None
    manual = row.answer.manual_score
    return manual if manual is not None else row.answer.auto_score


async def _attempt_view(db: AsyncSession, exam: Exam, attempt: ExamAttempt) -> GradingAttempt:
    rows = await list_paper(db, attempt.id)
    graders = await repository.grader_names(db, {r.answer.graded_by for r in rows if r.answer})
    questions = []
    for row in rows:
        aq, version, answer = row.question, row.version, row.answer
        assert answer is not None  # every question gets one at submit time
        is_text = row.type in question_grading.TEXT_TYPES
        questions.append(
            GradingQuestion(
                position=aq.position,
                question=results.exam_question(row),
                response=ExamResponse.model_validate(answer.response) if answer.response else None,
                points=float(aq.points),
                waiting=_waiting(row),
                score=_float(_score(row)),
                auto_score=_float(answer.auto_score),
                is_correct=answer.is_correct,
                correct_keys=None
                if is_text
                else question_grading.correct_keys(aq.option_order or (), version.options or ()),
                accepted_answers=list(version.accepted_answers or ()) if is_text else None,
                explanation=version.explanation,
                graded_by=graders.get(answer.graded_by) if answer.graded_by else None,
                graded_at=answer.graded_at,
                grade_reason=answer.grade_reason,
            )
        )
    user, department = await repository.person(db, attempt.user_id)
    return GradingAttempt(
        attempt=_summary(attempt),
        exam_id=exam.id,
        exam_title=exam.title,
        pass_score_pct=float(exam.pass_score_pct),
        results_published=results.results_published(exam, now_utc()),
        user=person_out(user, department),
        questions=questions,
        waiting_count=sum(q.waiting for q in questions),
        next_pending_attempt_id=await repository.next_pending(db, exam.id, besides=attempt.id),
    )


async def get_attempt(
    db: AsyncSession, redis: Redis, user: CurrentUser, attempt_id: uuid.UUID
) -> GradingAttempt:
    exam_id = await repository.exam_of_attempt(db, attempt_id)
    exam = await repository.find_exam(db, user, exam_id, lock=False) if exam_id else None
    if exam:
        await _submit_due(db, redis, user, exam, now_utc())
    exam, attempt = await _managed_attempt(db, user, attempt_id)
    return await _attempt_view(db, exam, attempt)


# ---------- Grading


async def grade_answer(
    db: AsyncSession, user: CurrentUser, attempt_id: uuid.UUID, position: int, data: GradeInput
) -> GradingAttempt:
    """The first grade of an answer that waited needs no reason; changing a score, the machine's
    or a colleague's, does (6a). Once nothing waits, the attempt has its result. A certificate
    already given and a course already finished stay, whatever the new score."""
    now = now_utc()
    exam, attempt = await _managed_attempt(db, user, attempt_id, lock=True)
    rows = await list_paper(db, attempt.id)
    row = next((r for r in rows if r.question.position == position), None)
    if row is None or row.answer is None:
        raise ProblemError(404, "NOT_FOUND", "Không có câu này trong đề")
    score, before = Decimal(str(data.score)), _score(row)
    if score > row.question.points:
        raise _refused("score", "OVER_POINTS")
    if before is not None and score != before and not data.reason:
        raise _refused("reason", "REQUIRED")
    if score != before:
        answer = row.answer
        answer.manual_score = score
        answer.is_correct = score == row.question.points
        answer.graded_by, answer.graded_at = user.user_id, now
        answer.grade_reason = data.reason
        audit.record(
            db,
            user.user_id,
            "exam.grade",
            "exam_attempt",
            attempt.id,
            before={"position": position, "score": _float(before)},
            after={"position": position, "score": float(score), "reason": data.reason},
        )
        await _work_out(db, exam, attempt, rows, now)
    view = await _attempt_view(db, exam, attempt)
    await db.commit()
    return view


def _refused(field: str, code: str) -> ProblemError:
    return ProblemError(
        400,
        "VALIDATION_FAILED",
        "Dữ liệu không hợp lệ",
        errors=[FieldError(field=field, code=code)],
    )


async def _work_out(
    db: AsyncSession, exam: Exam, attempt: ExamAttempt, rows: Sequence[PaperRow], now: datetime
) -> None:
    if any(_waiting(row) for row in rows):
        return
    attempt.score = sum((_score(row) or Decimal(0) for row in rows), Decimal(0))
    attempt.passed = attempts.passed(
        attempt.score, attempt.max_score or Decimal(0), exam.pass_score_pct
    )
    attempt.status = ExamAttemptStatus.GRADED
    await db.flush()
    if attempt.passed:  # both only once the results are published
        await certificates.issue_for_exam(db, exam, attempt, now)
        await lesson_completion.finish_by_exam(db, exam, [attempt.user_id], now)


async def publish_results(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID
) -> AuthoringExam:
    """UC-20 step 6. Publishing again is harmless."""
    now = now_utc()
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    if exam.status == ExamStatus.DRAFT:
        raise ProblemError(409, "EXAM_NOT_PUBLISHED", "Kỳ thi chưa xuất bản")
    affected = await attempts.submit_due(db, exam, now)
    waiting = await repository.waiting_answers(db, exam.id)
    if waiting:
        # What expired just now stays submitted, so that it can be graded.
        await db.commit()
        for user_id in affected:
            await exam_lock.refresh(db, redis, user_id, now)
        raise ProblemError(
            409, "PENDING_GRADING", "Còn câu chờ chấm", extensions={"pendingAnswerCount": waiting}
        )
    first_time = exam.results_published_at is None
    await attempts.publish_results(db, exam, now)
    if first_time:
        audit.record(db, user.user_id, "exam.publish_results", "exam", exam.id)
    return await commit(db, redis, await save(db, user, exam), affected)


# ---------- Extra attempts and time (6d)


async def set_override(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID, data: ExamOverrideInput
) -> ExamCandidateRow:
    """Replaces what the candidate had. Extra minutes also reach an attempt in progress, never
    past the closing time."""
    now = now_utc()
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    if exam.status != ExamStatus.PUBLISHED:
        raise ProblemError(409, "EXAM_NOT_PUBLISHED", "Kỳ thi chưa xuất bản hoặc đã lưu trữ")
    if not await repository.is_candidate(db, exam.id, data.user_id):
        raise ProblemError(404, "NOT_FOUND", "Người này không phải thí sinh của kỳ thi")
    await attempts.submit_due(db, exam, now)
    override = await repository.find_override(db, exam.id, data.user_id)
    before = _granted(override) if override else None
    if override is None:
        override = ExamOverride(id=uuid7(), exam_id=exam.id, user_id=data.user_id)
        db.add(override)
    override.extra_attempts = data.extra_attempts
    override.extra_minutes = data.extra_minutes
    override.reason = data.reason
    override.granted_by = user.user_id
    mine = (await repository.attempts_of(db, exam.id, [data.user_id])).get(data.user_id, [])
    for attempt in mine:
        if attempt.status == ExamAttemptStatus.IN_PROGRESS:
            ends = attempt.started_at + timedelta(
                minutes=exam.duration_minutes + data.extra_minutes
            )
            # Taking minutes back never ends an attempt that is running.
            attempt.deadline_at = max(attempt.deadline_at, ends)
    audit.record(
        db,
        user.user_id,
        "exam.override",
        "exam",
        exam.id,
        before=before,
        after={"userId": str(data.user_id), **_granted(override)},
    )
    await db.commit()
    await exam_lock.refresh(db, redis, data.user_id, now)
    who, department = await repository.person(db, data.user_id)
    statuses = {a.status for a in mine}
    if ExamAttemptStatus.PENDING_GRADING in statuses:
        state = CandidateState.PENDING_GRADING
    elif ExamAttemptStatus.IN_PROGRESS in statuses:
        state = CandidateState.IN_PROGRESS
    else:
        state = CandidateState.GRADED if mine else CandidateState.NOT_STARTED
    row = CandidateRow(who, department, state, override, Cursor(0, now, who.id))
    return _row(exam, row, mine)


def _granted(override: ExamOverride) -> dict[str, object]:
    return {
        "extraAttempts": override.extra_attempts,
        "extraMinutes": override.extra_minutes,
        "reason": override.reason,
    }
