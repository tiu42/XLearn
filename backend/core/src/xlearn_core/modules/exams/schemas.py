"""Request/response models for tag Exams (openapi/paths/exams.yaml). Nothing here calls AI."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import ConfigDict, Field, model_validator

from xlearn_core.common.db.models.bank import QuestionType
from xlearn_core.common.db.models.exam import ExamAttemptStatus
from xlearn_core.common.pagination import PageInfo
from xlearn_core.common.question_grading import KEYS
from xlearn_core.common.schemas import ApiModel


class ExamState(StrEnum):
    """Where an exam is in its life, from open_at and close_at alone (20/12/2026)."""

    UPCOMING = "UPCOMING"  # not open yet, or not scheduled
    ONGOING = "ONGOING"
    ENDED = "ENDED"


class MyExamRow(ApiModel):
    id: uuid.UUID
    title: str
    course_code: str | None
    state: ExamState
    open_at: datetime | None
    close_at: datetime | None
    duration_minutes: int  # extra minutes granted to the learner included
    question_count: int
    max_attempts: int  # extra attempts granted to the learner included
    attempts_used: int


class ExamStateCounts(ApiModel):
    all: int
    upcoming: int
    ongoing: int
    ended: int


class MyExamsPage(ApiModel):
    items: list[MyExamRow]
    page: PageInfo
    total_count: int
    counts: ExamStateCounts


class ExamStartAction(StrEnum):
    START = "START"
    RESUME = "RESUME"  # an attempt is in progress (UC-11 4b)
    BLOCKED = "BLOCKED"


class ExamStartBlockedReason(StrEnum):
    """Why "Bắt đầu" is locked (UC-10 3a)."""

    NOT_OPEN = "NOT_OPEN"
    CLOSED = "CLOSED"
    NO_ATTEMPTS_LEFT = "NO_ATTEMPTS_LEFT"


class ExamStart(ApiModel):
    action: ExamStartAction
    reason: ExamStartBlockedReason | None


class MyExamAttempt(ApiModel):
    id: uuid.UUID
    attempt_no: int
    status: ExamAttemptStatus
    started_at: datetime
    submitted_at: datetime | None
    # Null until the instructor publishes the results (UC-12 2b).
    score: float | None
    max_score: float | None
    passed: bool | None


class ExamLearnerView(ApiModel):
    """SCR-L20 (UC-10): the rules of an exam, the way in and the learner's attempts."""

    id: uuid.UUID
    title: str
    description: str | None
    state: ExamState
    course_code: str | None
    course_title: str | None
    open_at: datetime | None
    close_at: datetime | None
    duration_minutes: int  # extra minutes granted to the learner included
    question_count: int
    max_attempts: int  # extra attempts granted to the learner included
    attempts_used: int
    require_seb: bool
    start: ExamStart
    active_attempt_id: uuid.UUID | None
    results_published: bool
    my_attempts: list[MyExamAttempt]
    server_now: datetime


# ---------- Taking an exam (UC-11). Nothing sent here holds an answer or an explanation.


class ExamQuestionOption(ApiModel):
    key: str
    text: str


class ExamQuestion(ApiModel):
    """A question as the candidate sees it: no answer, explanation, topic or difficulty."""

    type: QuestionType
    stem: str
    options: list[ExamQuestionOption] | None


class ExamResponse(ApiModel):
    """selectedKeys for SINGLE / MULTI / TRUE_FALSE, textAnswer for FILL / SHORT_TEXT."""

    model_config = ConfigDict(extra="forbid")

    selected_keys: list[str] | None = Field(default=None, max_length=len(KEYS))
    text_answer: str | None = Field(default=None, max_length=20000)

    @model_validator(mode="after")
    def _known_keys(self) -> Self:
        keys = self.selected_keys or []
        if any(key not in KEYS or len(key) != 1 for key in keys):
            raise ValueError("selectedKeys holds A to H only")
        if len(set(keys)) != len(keys):
            raise ValueError("selectedKeys must not repeat")
        return self


class ExamAnswerInput(ApiModel):
    """Leave a field out to keep it; ``response: null`` clears the answer."""

    model_config = ConfigDict(extra="forbid")

    response: ExamResponse | None = None
    flagged: bool | None = None

    @model_validator(mode="after")
    def _something(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("send response, flagged or both")
        if "flagged" in self.model_fields_set and self.flagged is None:
            raise ValueError("flagged must be true or false")
        return self


class ExamAnswerSaved(ApiModel):
    position: int
    saved_at: datetime


class ExamAttemptQuestion(ApiModel):
    position: int
    points: float
    question: ExamQuestion
    response: ExamResponse | None
    flagged: bool


class ExamAttemptView(ApiModel):
    """SCR-L11: the paper of an attempt in progress, with what was saved. A submitted attempt
    comes back with its status and no questions: the page moves on."""

    id: uuid.UUID
    exam_id: uuid.UUID
    exam_title: str
    course_title: str | None
    attempt_no: int
    status: ExamAttemptStatus
    started_at: datetime
    deadline_at: datetime  # closing the exam by hand included
    server_now: datetime
    last_saved_at: datetime | None
    require_seb: bool
    questions: list[ExamAttemptQuestion]


class ExamReviewBlockedReason(StrEnum):
    """Why the questions of a submitted attempt are not shown (UC-12 3a), first reason first."""

    NEVER = "NEVER"  # the instructor does not allow the review
    NOT_PUBLISHED = "NOT_PUBLISHED"  # results not published yet (UC-12 2b)
    PENDING_GRADING = "PENDING_GRADING"  # an answer waits for the instructor (2a)
    NOT_CLOSED = "NOT_CLOSED"  # AFTER_CLOSE and the exam is still open
    IN_PROGRESS = "IN_PROGRESS"  # the user is taking an exam right now


class ExamAttemptRow(ApiModel):
    """A submitted attempt. Score and result stay null until published and graded."""

    id: uuid.UUID
    attempt_no: int
    status: ExamAttemptStatus
    started_at: datetime
    submitted_at: datetime | None
    auto_submitted: bool
    score: float | None
    max_score: float | None
    passed: bool | None


class ExamReviewQuestion(ApiModel):
    """One question of the review; what the review settings hide is null."""

    position: int
    question: ExamQuestion
    response: ExamResponse | None
    points: float
    score: float | None
    is_correct: bool | None
    correct_keys: list[str] | None
    accepted_answers: list[str] | None
    explanation: str | None


class ExamAttemptResult(ApiModel):
    """SCR-L12 (UC-12): the result of one attempt and, if allowed, its review. Shaped like
    QuizAttemptResult."""

    attempt: ExamAttemptRow
    exam_id: uuid.UUID
    exam_title: str
    results_published: bool
    attempts_used: int
    max_attempts: int  # extra attempts granted to the learner included
    correct_count: int | None
    question_count: int
    review_available: bool
    review_blocked_reason: ExamReviewBlockedReason | None
    review_available_at: datetime | None  # AFTER_CLOSE: when the exam closes
    questions: list[ExamReviewQuestion] | None


class ExamResult(ApiModel):
    """What submitting gives back. The score stays null until the instructor publishes the
    results, and while an answer waits to be graded by hand (UC-12 2a, 2b)."""

    attempt_id: uuid.UUID
    exam_id: uuid.UUID
    status: ExamAttemptStatus
    submitted_at: datetime | None
    auto_submitted: bool
    score: float | None
    max_score: float | None
    passed: bool | None
