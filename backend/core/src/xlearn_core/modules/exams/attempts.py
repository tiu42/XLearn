"""Exam attempts (UC-11): drawing the paper, saving answers, submitting and grading. Nothing
here touches AI (NFR-AI-08).

No timer runs on the server yet (as for quizzes, 18/12/2026): an attempt past its deadline is
submitted the next time anything reads or writes it, with the answers saved before the
deadline (UC-11 4a). Its deadline is the one fixed at the start, or the closing time of the
exam if that comes first (closing by hand writes close_at). A Core Worker job (attempt_expiry)
joins this with UC-21.
"""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import certificates, lesson_completion, question_grading
from xlearn_core.common.db.models.bank import QuestionType
from xlearn_core.common.db.models.exam import (
    Exam,
    ExamAnswer,
    ExamAttempt,
    ExamAttemptQuestion,
    ExamAttemptStatus,
)
from xlearn_core.common.question_grading import CHOICE_TYPES, KEYS, SHUFFLED_TYPES
from xlearn_core.modules.exams import repository
from xlearn_core.modules.exams.exam_lock import deadline
from xlearn_core.modules.exams.repository import Drawn, MyExam
from xlearn_core.modules.exams.schemas import ExamAnswerInput, ExamState
from xlearn_core.modules.exams.seb import SebRequest, seb_verified
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import ProblemError

_rng = random.SystemRandom()


def now_utc() -> datetime:
    return datetime.now(UTC)


def _not_found() -> ProblemError:
    return ProblemError(404, "NOT_FOUND", "Không tìm thấy lượt làm")


def _closed() -> ProblemError:
    return ProblemError(409, "ATTEMPT_CLOSED", "Lượt làm đã kết thúc")


def check_seb(exam: Exam, seb: SebRequest) -> None:
    """UC-11 2a: the same refusal as the exam detail (UC-10 3b)."""
    if not seb_verified(exam, seb):
        raise ProblemError(
            403,
            "SEB_REQUIRED",
            "Kỳ thi này chỉ làm được bằng Safe Exam Browser",
            extensions={"examTitle": exam.title},
        )


# ---------- Starting (UC-11 steps 1–3)


async def find_exam(
    db: AsyncSession, exam_id: uuid.UUID, user_id: uuid.UUID, now: datetime
) -> MyExam:
    found = await repository.get_my_exam(db, exam_id, user_id, now=now)
    if found is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy kỳ thi")
    return found


async def start(
    db: AsyncSession,
    user_id: uuid.UUID,
    exam_id: uuid.UUID,
    seb: SebRequest,
    client_ip: str | None,
) -> tuple[ExamAttempt, MyExam, bool]:
    """The attempt in progress if there is one (4b), else a new one; and whether it is new.
    The caller commits."""
    now = now_utc()
    check_seb((await find_exam(db, exam_id, user_id, now)).exam, seb)
    await repository.lock_candidate(db, exam_id, user_id)
    await repository.share_exam(db, exam_id)
    found = await find_exam(db, exam_id, user_id, now)
    exam = found.exam

    attempts = await repository.my_attempts(db, exam.id, user_id)
    current = next((a for a in attempts if a.status == ExamAttemptStatus.IN_PROGRESS), None)
    if current:
        await expire_if_due(db, exam, current, now)
        if current.status == ExamAttemptStatus.IN_PROGRESS:
            return current, found, False

    if found.state == ExamState.ENDED:
        raise ProblemError(422, "EXAM_NOT_OPEN", "Kỳ thi đã đóng", extensions={"reason": "CLOSED"})
    if found.state == ExamState.UPCOMING:
        raise ProblemError(
            422, "EXAM_NOT_OPEN", "Kỳ thi chưa mở", extensions={"reason": "NOT_OPEN"}
        )
    if len(attempts) >= exam.max_attempts + found.extra_attempts:
        raise ProblemError(409, "NO_ATTEMPTS_LEFT", "Bạn đã dùng hết số lượt làm bài")

    paper = await _draw(db, exam)
    if exam.shuffle_questions:
        _rng.shuffle(paper)
    ends = now + timedelta(minutes=exam.duration_minutes + found.extra_minutes)
    attempt = ExamAttempt(
        id=uuid7(),
        exam_id=exam.id,
        user_id=user_id,
        attempt_no=len(attempts) + 1,
        status=ExamAttemptStatus.IN_PROGRESS,
        started_at=now,
        deadline_at=min(ends, exam.close_at) if exam.close_at else ends,
        max_score=sum((points for points, _ in paper), Decimal(0)),
        seb_verified=exam.require_seb,  # check_seb passed
        client_ip=client_ip,
    )
    db.add(attempt)
    await db.flush()
    for position, (points, drawn) in enumerate(paper, start=1):
        db.add(
            ExamAttemptQuestion(
                attempt_id=attempt.id,
                position=position,
                question_id=drawn.question_id,
                question_version_id=drawn.version.id,
                points=points,
                option_order=_option_order(exam, drawn),
            )
        )
    await db.flush()
    return attempt, found, True


def _not_enough() -> ProblemError:
    return ProblemError(
        422, "NOT_ENOUGH_QUESTIONS", "Kỳ thi chưa đủ câu hỏi, vui lòng báo giảng viên"
    )


async def _draw(db: AsyncSession, exam: Exam) -> list[tuple[Decimal, Drawn]]:
    """Fixed questions in their order, then the random ones rule by rule, no question twice
    (UC-20 step 3). Every candidate gets a paper of the same shape: if a fixed question is no
    longer usable or a topic is short of questions, the attempt does not start (20/12/2026)."""
    fixed = await repository.list_fixed(db, exam.id)
    usable = await repository.eligible_questions(db, [q.question_id for q in fixed])
    if len(usable) < len(fixed):
        raise _not_enough()
    paper = [(q.points, usable[q.question_id]) for q in fixed]
    used = set(usable)
    for rule in await repository.list_rules(db, exam.id):
        drawn = await repository.draw(db, rule, used)
        if len(drawn) < rule.question_count:
            raise _not_enough()
        paper.extend((rule.points_each, d) for d in drawn)
        used.update(d.question_id for d in drawn)
    if not paper:
        raise _not_enough()
    return paper


def _option_order(exam: Exam, drawn: Drawn) -> list[str] | None:
    if drawn.type not in CHOICE_TYPES:
        return None
    order = [str(option["id"]) for option in drawn.version.options or ()][: len(KEYS)]
    if exam.shuffle_options and drawn.type in SHUFFLED_TYPES:
        _rng.shuffle(order)
    return order


# ---------- Reading and saving (step 4)


@dataclass(frozen=True)
class OpenAttempt:
    attempt: ExamAttempt
    exam: Exam


async def open_attempt(
    db: AsyncSession,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    seb: SebRequest | None,
    now: datetime,
    *,
    lock: bool = False,
) -> OpenAttempt:
    """The caller's attempt, submitted first if its time is up (the caller commits). Someone
    else's answers 404. ``lock`` holds it FOR UPDATE until the transaction ends. ``seb`` None:
    no SEB check, for reading the result of an attempt (UC-12)."""
    attempt = await repository.find_attempt(db, attempt_id, user_id, lock=lock)
    if attempt is None:
        raise _not_found()
    exam = await db.get(Exam, attempt.exam_id)
    assert exam is not None
    if seb is not None:
        check_seb(exam, seb)
    if attempt.status == ExamAttemptStatus.IN_PROGRESS and now >= deadline(attempt, exam):
        if not lock:  # grading needs the row to itself
            locked = await repository.find_attempt(db, attempt_id, user_id, lock=True)
            assert locked is not None
            attempt = locked
        await expire_if_due(db, exam, attempt, now)
    return OpenAttempt(attempt, exam)


async def expire_if_due(db: AsyncSession, exam: Exam, attempt: ExamAttempt, now: datetime) -> bool:
    """UC-11 4a: time is up, so the attempt is submitted as it was at its deadline."""
    ends = deadline(attempt, exam)
    if attempt.status == ExamAttemptStatus.IN_PROGRESS and now >= ends:
        await submit(db, exam, attempt, submitted_at=ends, auto=True)
        return True
    return False


async def save_answer(
    db: AsyncSession,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    position: int,
    answer: ExamAnswerInput,
    seb: SebRequest,
) -> datetime:
    """Overwrites, so sending the same answer twice is harmless. The caller commits."""
    now = now_utc()
    opened = await open_attempt(db, user_id, attempt_id, seb, now)
    if opened.attempt.status != ExamAttemptStatus.IN_PROGRESS:
        await db.commit()  # keeps an attempt that expired just now
        raise _closed()
    found = await repository.find_paper_question(db, attempt_id, position)
    if found is None:
        raise ProblemError(404, "NOT_FOUND", "Không có câu này trong đề")
    question, qtype = found
    values: dict[str, Any] = {"saved_at": now}
    if "response" in answer.model_fields_set:
        values["response"] = _checked_response(answer, qtype, len(question.option_order or ()))
    if answer.flagged is not None:
        values["flagged"] = answer.flagged
    await repository.save_answer(db, attempt_id, position, values)
    return now


def _checked_response(
    answer: ExamAnswerInput, qtype: QuestionType, option_count: int
) -> dict[str, Any] | None:
    """The answer as stored; an empty one is no answer."""
    response = answer.response
    if response is None:
        return None
    invalid = ProblemError(400, "VALIDATION_FAILED", "Câu trả lời không hợp với loại câu hỏi")
    if qtype in question_grading.TEXT_TYPES:
        if response.selected_keys is not None:
            raise invalid
        text = (response.text_answer or "").strip()
        return {"textAnswer": text} if text else None
    if response.text_answer is not None:
        raise invalid
    keys = sorted(response.selected_keys or ())
    if any(KEYS.index(key) >= option_count for key in keys):
        raise invalid
    if qtype != QuestionType.MULTI and len(keys) > 1:
        raise invalid
    return {"selectedKeys": keys} if keys else None


# ---------- Submitting and grading (steps 5–6)


async def submit(
    db: AsyncSession, exam: Exam, attempt: ExamAttempt, *, submitted_at: datetime, auto: bool
) -> None:
    """Grades every question automatically. A SHORT_TEXT answer that matches no accepted answer
    waits for the instructor (6a): the attempt is PENDING_GRADING, without score or result,
    until UC-20 grades it. A passed attempt gives the exam's certificate (UC-13) and may finish
    the course, if the results are already published. The caller holds the attempt FOR UPDATE and
    commits."""
    total = Decimal(0)
    pending = False
    for row in await repository.list_paper(db, attempt.id):
        aq, version = row.question, row.version
        response = row.answer.response if row.answer else None
        text = (response or {}).get("textAnswer") or ""
        waits = (
            row.type == QuestionType.SHORT_TEXT
            and bool(text)
            and not question_grading.text_matches(text, version.accepted_answers)
        )
        if waits:
            pending = True
            is_correct, score = None, None
        else:
            is_correct = question_grading.is_correct(
                row.type, aq.option_order, version.options, version.accepted_answers, response
            )
            score = aq.points if is_correct else Decimal(0)
            total += score
        if row.answer is None:
            db.add(
                ExamAnswer(
                    attempt_id=attempt.id,
                    position=aq.position,
                    response=None,
                    flagged=False,
                    saved_at=submitted_at,
                    is_correct=is_correct,
                    auto_score=score,
                )
            )
        else:
            row.answer.is_correct = is_correct
            row.answer.auto_score = score

    attempt.submitted_at = submitted_at
    attempt.auto_submitted = auto
    if pending:
        attempt.status = ExamAttemptStatus.PENDING_GRADING
        attempt.score = None
        attempt.passed = None
    else:
        attempt.status = ExamAttemptStatus.GRADED
        attempt.score = total
        attempt.passed = passed(total, attempt.max_score or Decimal(0), exam.pass_score_pct)
    await db.flush()
    if attempt.passed:
        await certificates.issue_for_exam(db, exam, attempt, submitted_at)
        await lesson_completion.finish_by_exam(db, exam, [attempt.user_id], submitted_at)


async def submit_due(db: AsyncSession, exam: Exam, now: datetime) -> list[uuid.UUID]:
    """Every attempt at the exam whose time is up, submitted as it was; whose they were. For the
    instructor's side: before the exam changes, and when it is closed by hand. The caller
    commits, then refreshes the exam lock of those users."""
    due = [
        attempt
        for attempt in await repository.lock_in_progress(db, exam.id)
        if now >= deadline(attempt, exam)
    ]
    for attempt in due:
        await expire_if_due(db, exam, attempt, now)
    return [attempt.user_id for attempt in due]


async def running(db: AsyncSession, exam: Exam) -> list[uuid.UUID]:
    """Who has an attempt at the exam in progress."""
    return [attempt.user_id for attempt in await repository.lock_in_progress(db, exam.id)]


async def publish_results(db: AsyncSession, exam: Exam, now: datetime) -> None:
    """Every graded attempt shows its score from now on, passed ones give their certificate and
    may finish the course (UC-20 step 6). Again later: only what is missing. The caller holds
    the exam and commits."""
    if exam.results_published_at is None or exam.results_published_at > now:
        exam.results_published_at = now
        await db.flush()
    passed_attempts = await repository.list_passed(db, exam.id)
    for attempt in passed_attempts:
        await certificates.issue_for_exam(db, exam, attempt, now)
    await lesson_completion.finish_by_exam(db, exam, {a.user_id for a in passed_attempts}, now)


def passed(score: Decimal, max_score: Decimal, pass_score_pct: Decimal) -> bool:
    """score / max ≥ pass % (an exam worth nothing is passed only with a pass mark of 0)."""
    return score * 100 >= pass_score_pct * max_score


async def submit_by_learner(
    db: AsyncSession, user_id: uuid.UUID, attempt_id: uuid.UUID, seb: SebRequest
) -> OpenAttempt:
    """UC-11 step 5. Submitting an attempt already submitted (another tab, time up) is not an
    error: the candidate gets its result. The caller commits."""
    now = now_utc()
    opened = await open_attempt(db, user_id, attempt_id, seb, now, lock=True)
    if opened.attempt.status == ExamAttemptStatus.IN_PROGRESS:
        await submit(db, opened.exam, opened.attempt, submitted_at=now, auto=False)
    return opened
