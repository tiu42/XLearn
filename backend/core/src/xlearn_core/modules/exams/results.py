"""What a learner may see of a submitted exam attempt (UC-12; 8.5): the score once the
instructor publishes the results, and the review the instructor allows, built like the quiz
review (UC-08). Nothing here calls AI (NFR-AI-08).

The review opens only when all of these hold (20/12/2026):
- review_mode allows it: IMMEDIATE, or AFTER_CLOSE once the exam has closed (never while
  close_at is null, as for quizzes); NEVER, the default, shows the score only (3a);
- the results are published and the attempt is not waiting for the instructor: right and wrong
  would give the score away before it is published (2a, 2b);
- the user is not taking an exam: a review in another tab would hold answers.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from xlearn_core.common import question_grading
from xlearn_core.common.db.models.exam import (
    Exam,
    ExamAttempt,
    ExamAttemptStatus,
    ReviewMode,
)
from xlearn_core.common.question_grading import KEYS
from xlearn_core.modules.exams.repository import PaperRow
from xlearn_core.modules.exams.schemas import (
    ExamAttemptRow,
    ExamQuestion,
    ExamQuestionOption,
    ExamResponse,
    ExamReviewBlockedReason,
    ExamReviewQuestion,
)


def results_published(exam: Exam, now: datetime) -> bool:
    return exam.results_published_at is not None and exam.results_published_at <= now


def score_shown(attempt: ExamAttempt, published: bool) -> bool:
    """A PENDING_GRADING attempt has no final score yet (UC-12 2a), and nothing shows before
    the instructor publishes the results (2b)."""
    return published and attempt.status in (ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.GRADED)


def attempt_row(attempt: ExamAttempt, published: bool) -> ExamAttemptRow:
    shown = score_shown(attempt, published)
    return ExamAttemptRow(
        id=attempt.id,
        attempt_no=attempt.attempt_no,
        status=attempt.status,
        started_at=attempt.started_at,
        submitted_at=attempt.submitted_at,
        auto_submitted=attempt.auto_submitted,
        score=float(attempt.score) if shown and attempt.score is not None else None,
        max_score=float(attempt.max_score) if shown and attempt.max_score is not None else None,
        passed=attempt.passed if shown else None,
    )


def review_blocked(
    exam: Exam, attempt: ExamAttempt, now: datetime, *, taking: bool
) -> tuple[ExamReviewBlockedReason | None, datetime | None]:
    """(why the review is closed, when it opens if that is known); (None, None) when open."""
    if exam.review_mode == ReviewMode.NEVER:
        return ExamReviewBlockedReason.NEVER, None
    if not results_published(exam, now):
        return ExamReviewBlockedReason.NOT_PUBLISHED, None
    if attempt.status == ExamAttemptStatus.PENDING_GRADING:
        return ExamReviewBlockedReason.PENDING_GRADING, None
    if exam.review_mode == ReviewMode.AFTER_CLOSE and (
        exam.close_at is None or now < exam.close_at
    ):
        return ExamReviewBlockedReason.NOT_CLOSED, exam.close_at
    if taking:
        return ExamReviewBlockedReason.IN_PROGRESS, None
    return None, None


def exam_question(row: PaperRow) -> ExamQuestion:
    """A question of an attempt as the candidate saw it, options keyed A–H in their order."""
    texts = {option["id"]: option["text"] for option in row.version.options or ()}
    order = row.question.option_order
    return ExamQuestion(
        type=row.type,
        stem=row.version.stem,
        options=[
            ExamQuestionOption(key=KEYS[i], text=texts[option_id])
            for i, option_id in enumerate(order)
        ]
        if order is not None
        else None,
    )


def review_questions(exam: Exam, rows: Sequence[PaperRow]) -> list[ExamReviewQuestion]:
    """Call only once the review is open; the three show-flags pick what it holds."""
    out: list[ExamReviewQuestion] = []
    for row in rows:
        aq, version, answer = row.question, row.version, row.answer
        is_text = row.type in question_grading.TEXT_TYPES
        show_answer = exam.review_show_answer
        correctness = exam.review_show_correctness
        score = None
        if answer is not None:
            score = answer.manual_score if answer.manual_score is not None else answer.auto_score
        out.append(
            ExamReviewQuestion(
                position=aq.position,
                question=exam_question(row),
                response=ExamResponse.model_validate(answer.response)
                if answer is not None and answer.response
                else None,
                points=float(aq.points),
                score=float(score) if correctness and score is not None else None,
                is_correct=answer.is_correct if correctness and answer is not None else None,
                correct_keys=question_grading.correct_keys(
                    aq.option_order or (), version.options or ()
                )
                if show_answer and not is_text
                else None,
                accepted_answers=list(version.accepted_answers or ())
                if show_answer and is_text
                else None,
                explanation=version.explanation if exam.review_show_explanation else None,
            )
        )
    return out
