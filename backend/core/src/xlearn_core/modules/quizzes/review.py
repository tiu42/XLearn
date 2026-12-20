"""What a learner may see of an attempt: the questions without answers while taking it, and
after it the part the review policy allows (UC-08 step 5, 5b, 5c; 8.5)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from xlearn_core.common import question_grading
from xlearn_core.common.db.models.bank import QuestionType, QuestionVersion
from xlearn_core.common.db.models.content import Quiz, QuizReviewPolicy
from xlearn_core.common.db.models.learning import QuizAttempt, QuizAttemptQuestion
from xlearn_core.common.question_grading import KEYS
from xlearn_core.modules.quizzes.schemas import (
    LearnerQuestion,
    QuestionOption,
    QuizAttemptRow,
    QuizResponse,
    ReviewQuestion,
)

AttemptQuestionRow = tuple[QuizAttemptQuestion, QuestionVersion, QuestionType]


def learner_question(
    version: QuestionVersion, qtype: QuestionType, option_order: Sequence[str] | None
) -> LearnerQuestion:
    texts = {option["id"]: option["text"] for option in version.options or ()}
    return LearnerQuestion(
        question_version_id=version.id,
        type=qtype,
        stem=version.stem,
        options=[
            QuestionOption(key=KEYS[i], text=texts[option_id])
            for i, option_id in enumerate(option_order)
        ]
        if option_order is not None
        else None,
    )


def response_out(response: dict[str, Any] | None) -> QuizResponse | None:
    return QuizResponse.model_validate(response) if response else None


def attempt_row(attempt: QuizAttempt) -> QuizAttemptRow:
    return QuizAttemptRow(
        id=attempt.id,
        attempt_no=attempt.attempt_no,
        status=attempt.status,
        started_at=attempt.started_at,
        submitted_at=attempt.submitted_at,
        auto_submitted=attempt.auto_submitted,
        score=float(attempt.score) if attempt.score is not None else None,
        max_score=float(attempt.max_score),
        passed=attempt.passed,
    )


def availability(quiz: Quiz, now: datetime) -> tuple[bool, datetime | None]:
    """(may the learner review now, from when they may). AFTER_CLOSE without a closing time
    never opens, as in Moodle."""
    if quiz.review_policy == QuizReviewPolicy.AFTER_SUBMIT:
        return True, None
    if quiz.review_policy == QuizReviewPolicy.AFTER_CLOSE and quiz.closes_at is not None:
        return now >= quiz.closes_at, None if now >= quiz.closes_at else quiz.closes_at
    return False, None


def correctness_shown(quiz: Quiz, now: datetime) -> bool:
    return availability(quiz, now)[0] and quiz.review_show_correctness


def review_questions(quiz: Quiz, rows: Sequence[AttemptQuestionRow]) -> list[ReviewQuestion]:
    """Call only once the review is available; the three flags pick what it holds."""
    out: list[ReviewQuestion] = []
    for aq, version, qtype in rows:
        is_text = qtype in question_grading.TEXT_TYPES
        answer = quiz.review_show_answer
        out.append(
            ReviewQuestion(
                position=aq.position,
                question=learner_question(version, qtype, aq.option_order),
                response=response_out(aq.response),
                points=float(aq.points),
                score=float(aq.score)
                if quiz.review_show_correctness and aq.score is not None
                else None,
                is_correct=aq.is_correct if quiz.review_show_correctness else None,
                correct_keys=question_grading.correct_keys(
                    aq.option_order or (), version.options or ()
                )
                if answer and not is_text
                else None,
                accepted_answers=list(version.accepted_answers or ())
                if answer and is_text
                else None,
                explanation=version.explanation if quiz.review_show_explanation else None,
            )
        )
    return out
