"""Request/response models for tag Quizzes (openapi/paths/quizzes.yaml).

What learners receive never holds an answer before the review allows it (8.5): no isCorrect
in options, no accepted answers, no explanation, no topic or difficulty.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import ConfigDict, Field, model_validator

from xlearn_core.common.db.models.bank import QuestionType
from xlearn_core.common.db.models.content import QuizGradingMethod, QuizReviewPolicy
from xlearn_core.common.db.models.learning import QuizAttemptStatus
from xlearn_core.common.schemas import ApiModel

# Option keys as shown, after shuffling. A question has at most 8 options.
KEYS = "ABCDEFGH"


class QuestionOption(ApiModel):
    key: str
    text: str


class LearnerQuestion(ApiModel):
    question_version_id: uuid.UUID
    type: QuestionType
    stem: str
    options: list[QuestionOption] | None


class QuizResponse(ApiModel):
    """selectedKeys for SINGLE / MULTI / TRUE_FALSE, textAnswer for FILL."""

    model_config = ConfigDict(extra="forbid")

    selected_keys: list[str] | None = Field(default=None, max_length=len(KEYS))
    text_answer: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _known_keys(self) -> Self:
        keys = self.selected_keys or []
        if any(key not in KEYS or len(key) != 1 for key in keys):
            raise ValueError("selectedKeys holds A to H only")
        if len(set(keys)) != len(keys):
            raise ValueError("selectedKeys must not repeat")
        return self


class QuizAnswerInput(ApiModel):
    """Leave a field out to keep it; ``response: null`` clears the answer."""

    model_config = ConfigDict(extra="forbid")

    response: QuizResponse | None = None
    flagged: bool | None = None

    @model_validator(mode="after")
    def _something(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("send response, flagged or both")
        if "flagged" in self.model_fields_set and self.flagged is None:
            raise ValueError("flagged must be true or false")
        return self


class QuizAnswerSaved(ApiModel):
    saved_at: datetime


class QuizAttemptQuestion(ApiModel):
    position: int
    points: float
    question: LearnerQuestion
    response: QuizResponse | None
    flagged: bool


class QuizAttempt(ApiModel):
    id: uuid.UUID
    lesson_id: uuid.UUID
    attempt_no: int
    status: QuizAttemptStatus
    started_at: datetime
    deadline_at: datetime | None
    server_now: datetime
    last_saved_at: datetime | None
    questions: list[QuizAttemptQuestion]


class QuizAttemptRow(ApiModel):
    id: uuid.UUID
    attempt_no: int
    status: QuizAttemptStatus
    started_at: datetime
    submitted_at: datetime | None
    auto_submitted: bool
    score: float | None
    max_score: float
    passed: bool | None


class CannotStartReason(StrEnum):
    NO_QUESTIONS = "NO_QUESTIONS"
    NOT_OPEN_YET = "NOT_OPEN_YET"
    CLOSED = "CLOSED"
    NO_ATTEMPTS_LEFT = "NO_ATTEMPTS_LEFT"


class QuizIntro(ApiModel):
    lesson_id: uuid.UUID
    opens_at: datetime | None
    closes_at: datetime | None
    time_limit_minutes: int | None
    max_attempts: int | None
    attempts_left: int | None
    question_count: int
    total_points: float
    grading_method: QuizGradingMethod
    pass_score: float
    review_policy: QuizReviewPolicy
    grade: float | None
    passed: bool | None
    in_progress_attempt_id: uuid.UUID | None
    in_progress_deadline_at: datetime | None
    server_now: datetime
    can_start: bool
    cannot_start_reason: CannotStartReason | None
    attempts: list[QuizAttemptRow]


class ReviewQuestion(ApiModel):
    position: int
    question: LearnerQuestion
    response: QuizResponse | None
    points: float
    score: float | None
    is_correct: bool | None
    correct_keys: list[str] | None
    accepted_answers: list[str] | None
    explanation: str | None


class QuizAttemptResult(ApiModel):
    attempt: QuizAttemptRow
    lesson_completed: bool
    grade: float | None
    passed: bool | None
    pass_score: float
    grading_method: QuizGradingMethod
    attempts_used: int
    max_attempts: int | None
    correct_count: int | None
    question_count: int
    review_available: bool
    review_available_at: datetime | None
    questions: list[ReviewQuestion] | None


# ---------- In-video questions (UC-05 steps 4–5)


class AttemptSubmit(ApiModel):
    """AttemptSubmit (8.5): an answer, or ``skipped: true`` without one."""

    model_config = ConfigDict(extra="forbid")

    attempt_id: uuid.UUID
    selected_keys: list[str] | None = Field(default=None, max_length=len(KEYS))
    skipped: bool = False
    response_time_ms: int | None = Field(default=None, ge=0, le=86_400_000)

    @model_validator(mode="after")
    def _answer_or_skip(self) -> Self:
        keys = self.selected_keys or []
        if any(key not in KEYS or len(key) != 1 for key in keys):
            raise ValueError("selectedKeys holds A to H only")
        if len(set(keys)) != len(keys):
            raise ValueError("selectedKeys must not repeat")
        if self.skipped and keys:
            raise ValueError("a skipped question has no selectedKeys")
        if not self.skipped and not keys:
            raise ValueError("choose at least one option, or skip")
        return self


class AttemptFeedback(ApiModel):
    """The result of an in-video question (UC-05 step 5, 5a). A skipped one reveals nothing."""

    attempt_id: uuid.UUID
    skipped: bool
    is_correct: bool | None
    selected_keys: list[str]
    correct_keys: list[str]
    explanation: str | None


class CheckpointQuestion(ApiModel):
    checkpoint_id: uuid.UUID
    at_ms: int
    allow_skip: bool
    question: LearnerQuestion
    previous: AttemptFeedback | None
