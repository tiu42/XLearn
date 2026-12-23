"""Regrading a question after its answer was changed (UC-20 6b). Editing a bank question makes
a new version; an attempt keeps the version it was drawn with until the instructor regrades
that question, which moves every submitted attempt to the current version and grades it again.
No AI (NFR-AI-08)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, certificates, lesson_completion, question_grading
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.bank import Question, QuestionType, QuestionVersion
from xlearn_core.common.db.models.exam import (
    Exam,
    ExamAttempt,
    ExamAttemptQuestion,
    ExamAttemptStatus,
    ExamStatus,
)
from xlearn_core.common.schemas import ApiModel
from xlearn_core.modules.exams import attempts, results
from xlearn_core.modules.exams.authoring import managed, now_utc
from xlearn_core.modules.exams.repository import PaperRow, list_paper
from xlearn_shared.problem import ProblemError

DONE = (
    ExamAttemptStatus.SUBMITTED,
    ExamAttemptStatus.PENDING_GRADING,
    ExamAttemptStatus.GRADED,
)


class RegradeCandidate(ApiModel):
    question_id: uuid.UUID
    stem: str
    current_version_no: int
    attempts: int  # submitted attempts with this question
    outdated: int  # of which on an older version


class RegradeResult(ApiModel):
    attempts: int
    changed: int


async def candidates(
    db: AsyncSession, user: CurrentUser, exam_id: uuid.UUID
) -> list[RegradeCandidate]:
    """Questions of submitted attempts whose bank version is newer than the one answered."""
    exam = await managed(db, user, exam_id)
    outdated = func.count().filter(
        ExamAttemptQuestion.question_version_id != Question.current_version_id
    )
    rows = await db.execute(
        select(
            Question.id,
            QuestionVersion.stem,
            QuestionVersion.version_no,
            func.count(),
            outdated,
        )
        .select_from(ExamAttemptQuestion)
        .join(ExamAttempt, ExamAttempt.id == ExamAttemptQuestion.attempt_id)
        .join(Question, Question.id == ExamAttemptQuestion.question_id)
        .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
        .where(ExamAttempt.exam_id == exam.id, ExamAttempt.status.in_(DONE))
        .group_by(Question.id, QuestionVersion.stem, QuestionVersion.version_no)
        .having(outdated > 0)
        .order_by(func.min(ExamAttemptQuestion.position), Question.id)
    )
    return [
        RegradeCandidate(
            question_id=qid, stem=stem, current_version_no=no, attempts=n, outdated=old
        )
        for qid, stem, no, n, old in rows
    ]


async def regrade(
    db: AsyncSession, user: CurrentUser, exam_id: uuid.UUID, question_id: uuid.UUID
) -> RegradeResult:
    """Whoever grades the exam (owner, invited instructor, admin). A manual score stays; an
    attempt that passes now gets the certificate once results are published, one that no longer
    passes keeps a certificate already given (as with grading by hand)."""
    now = now_utc()
    exam = await managed(db, user, exam_id, lock=True)
    if exam.status == ExamStatus.DRAFT:
        raise ProblemError(409, "EXAM_NOT_PUBLISHED", "Kỳ thi chưa xuất bản")
    current = await db.scalar(
        select(QuestionVersion)
        .join(Question, Question.current_version_id == QuestionVersion.id)
        .where(Question.id == question_id)
    )
    touched = list(
        await db.scalars(
            select(ExamAttempt)
            .join(ExamAttemptQuestion, ExamAttemptQuestion.attempt_id == ExamAttempt.id)
            .where(
                ExamAttempt.exam_id == exam.id,
                ExamAttempt.status.in_(DONE),
                ExamAttemptQuestion.question_id == question_id,
            )
            .order_by(ExamAttempt.id)
            .with_for_update(of=ExamAttempt)
        )
    )
    if current is None or not touched:
        raise ProblemError(404, "NOT_FOUND", "Không có bài làm nào có câu hỏi này")
    changes: list[dict[str, object]] = []
    for attempt in touched:
        before = (attempt.status, attempt.score, attempt.passed)
        rows = await list_paper(db, attempt.id)
        moved = False
        for row in rows:
            if row.question.question_id == question_id and row.version.id != current.id:
                row.question.question_version_id = current.id
                _grade(row, current)
                moved = True
        if not moved:
            continue
        await db.flush()
        await _work_out(db, exam, attempt, await list_paper(db, attempt.id), now)
        after = (attempt.status, attempt.score, attempt.passed)
        if after != before:
            changes.append(
                {
                    "attemptId": str(attempt.id),
                    "before": _state(*before),
                    "after": _state(*after),
                }
            )
    # Recorded even when no score changed: the attempts moved to the new version.
    audit.record(
        db,
        user.user_id,
        "exam.regrade",
        "exam",
        exam.id,
        after={
            "questionId": str(question_id),
            "versionNo": current.version_no,
            "attempts": len(touched),
            "changes": changes,
        },
    )
    await db.commit()
    return RegradeResult(attempts=len(touched), changed=len(changes))


def _state(status: ExamAttemptStatus, score: Decimal | None, passed: bool | None) -> object:
    return {
        "status": str(status),
        "score": float(score) if score is not None else None,
        "passed": passed,
    }


def _grade(row: PaperRow, version: QuestionVersion) -> None:
    """The answer against the new version, as submitting does (UC-11): a SHORT_TEXT that
    matches nothing waits for the instructor, unless they already gave it a score."""
    answer = row.answer
    if answer is None:
        return
    response = answer.response
    text = (response or {}).get("textAnswer") or ""
    if (
        row.type == QuestionType.SHORT_TEXT
        and text
        and not question_grading.text_matches(text, version.accepted_answers)
    ):
        answer.is_correct, answer.auto_score = None, None
    else:
        right = question_grading.is_correct(
            row.type, row.question.option_order, version.options, version.accepted_answers, response
        )
        answer.is_correct = right
        answer.auto_score = row.question.points if right else Decimal(0)
    if answer.manual_score is not None:
        answer.is_correct = answer.manual_score == row.question.points


async def _work_out(
    db: AsyncSession, exam: Exam, attempt: ExamAttempt, rows: Sequence[PaperRow], now: datetime
) -> None:
    def score_of(row: PaperRow) -> Decimal | None:
        if row.answer is None:
            return Decimal(0)
        manual = row.answer.manual_score
        return manual if manual is not None else row.answer.auto_score

    scores = [score_of(row) for row in rows]
    if any(score is None for score in scores):
        attempt.status = ExamAttemptStatus.PENDING_GRADING
        attempt.score = None
        attempt.passed = None
        return
    attempt.score = sum((s for s in scores if s is not None), Decimal(0))
    attempt.passed = attempts.passed(
        attempt.score, attempt.max_score or Decimal(0), exam.pass_score_pct
    )
    attempt.status = ExamAttemptStatus.GRADED
    await db.flush()
    if attempt.passed and results.results_published(exam, now):
        await certificates.issue_for_exam(db, exam, attempt, now)
        await lesson_completion.finish_by_exam(db, exam, [attempt.user_id], now)
