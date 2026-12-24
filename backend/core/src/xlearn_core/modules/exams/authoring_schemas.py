"""Request/response models for managing exams (UC-20, openapi/paths/exam-authoring.yaml)."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import AfterValidator, AwareDatetime, ConfigDict, Field, StringConstraints
from pydantic import model_validator as _model_validator

from xlearn_core.common.db.models.bank import QuestionDifficulty, QuestionType
from xlearn_core.common.db.models.exam import (
    ExamAttemptStatus,
    ExamGradingMethod,
    ReviewMode,
    SebConfigSource,
)
from xlearn_core.common.instructors import AuthoringInstructor, CourseRole
from xlearn_core.common.pagination import PageInfo
from xlearn_core.common.schemas import ApiModel
from xlearn_core.modules.exams.schemas import ExamQuestion, ExamResponse

MAX_QUESTIONS = 200
MAX_RULES = 50
MAX_PEOPLE = 2000
MAX_TARGETS = 100


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("must not contain NUL")
    return value


Text250 = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=250),
    AfterValidator(_no_nul),
]
LongText = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=5000), AfterValidator(_no_nul)
]
Reason300 = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=300),
    AfterValidator(_no_nul),
]
Reason500 = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500), AfterValidator(_no_nul)
]
WebUrl = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^(https?://[^\s]+)?$")
]
BrowserExamKey = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[0-9A-Fa-f]{64}$")
]
Points = Annotated[float, Field(ge=0, le=1000, multiple_of=0.01)]


class AuthoringExamState(StrEnum):
    """The tabs of the list: a draft, or where a published exam is by its times."""

    DRAFT = "DRAFT"
    UPCOMING = "UPCOMING"
    ONGOING = "ONGOING"
    ENDED = "ENDED"
    ARCHIVED = "ARCHIVED"


_NULLABLE = {"description", "open_at", "close_at", "certificate_validity_months", "seb_quit_url"}


class ExamPatch(ApiModel):
    """Only the fields sent change."""

    model_config = ConfigDict(extra="forbid")

    title: Text250 | None = None
    description: LongText | None = None
    open_at: AwareDatetime | None = None
    close_at: AwareDatetime | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=600)
    max_attempts: int | None = Field(default=None, ge=1, le=10)
    grading_method: ExamGradingMethod | None = None
    pass_score_pct: float | None = Field(default=None, ge=0, le=100, multiple_of=0.01)
    shuffle_questions: bool | None = None
    shuffle_options: bool | None = None
    publish_on_submit: bool | None = None
    review_mode: ReviewMode | None = None
    review_show_correctness: bool | None = None
    review_show_answer: bool | None = None
    review_show_explanation: bool | None = None
    require_seb: bool | None = None
    seb_browser_exam_keys: list[BrowserExamKey] | None = Field(default=None, max_length=20)
    seb_quit_url: WebUrl | None = None
    issues_certificate: bool | None = None
    certificate_validity_months: int | None = Field(default=None, ge=1, le=120)

    @_model_validator(mode="after")
    def _null_only_where_allowed(self) -> Self:
        for name in self.model_fields_set - _NULLABLE:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class ExamInput(ExamPatch):
    """The course is chosen once: the questions of the exam come from it."""

    title: Text250
    course_id: uuid.UUID | None = None
    duration_minutes: int = Field(ge=1, le=600)
    pass_score_pct: float = Field(ge=0, le=100, multiple_of=0.01)

    @_model_validator(mode="after")
    def _null_only_where_allowed(self) -> Self:
        for name in self.model_fields_set - _NULLABLE - {"course_id"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class ExamFixedInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    question_id: uuid.UUID
    points: Points


class ExamRuleInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    topic_id: uuid.UUID
    difficulty: QuestionDifficulty | None = None  # None: any
    question_count: int = Field(ge=1, le=MAX_QUESTIONS)
    points_each: Points


class ExamQuestionsInput(ApiModel):
    """The whole paper: fixed questions in their order, then the rules."""

    model_config = ConfigDict(extra="forbid")

    fixed: list[ExamFixedInput] = Field(max_length=MAX_QUESTIONS)
    rules: list[ExamRuleInput] = Field(max_length=MAX_RULES)

    @_model_validator(mode="after")
    def _once_each(self) -> Self:
        if len({q.question_id for q in self.fixed}) != len(self.fixed):
            raise ValueError("a question can be in the exam only once")
        if len({(r.topic_id, r.difficulty) for r in self.rules}) != len(self.rules):
            raise ValueError("one rule per topic and difficulty")
        if len(self.fixed) + sum(r.question_count for r in self.rules) > MAX_QUESTIONS:
            raise ValueError(f"at most {MAX_QUESTIONS} questions")
        return self


class ExamAssigneesInput(ApiModel):
    """The whole list of targets."""

    model_config = ConfigDict(extra="forbid")

    course_ids: list[uuid.UUID] = Field(default=[], max_length=MAX_TARGETS)
    department_ids: list[uuid.UUID] = Field(default=[], max_length=MAX_TARGETS)
    group_ids: list[uuid.UUID] = Field(default=[], max_length=MAX_TARGETS)  # user groups (UC-22)
    user_ids: list[uuid.UUID] = Field(default=[], max_length=MAX_PEOPLE)


class ExamOverrideInput(ApiModel):
    """What the candidate has on top of everyone else: replaces what they had before."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    extra_attempts: int = Field(default=0, ge=0, le=5)
    extra_minutes: int = Field(default=0, ge=0, le=240)
    reason: Reason300


class GradeInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    score: float = Field(ge=0, le=1000, multiple_of=0.01)
    reason: Reason500 | None = None


# ---------- What comes back


class ExamCourseRef(ApiModel):
    id: uuid.UUID
    title: str
    code: str


class AuthoringExamRow(ApiModel):
    id: uuid.UUID
    title: str
    cover_url: str | None  # its own, else its course's
    course: ExamCourseRef | None
    state: AuthoringExamState
    open_at: datetime | None
    close_at: datetime | None
    require_seb: bool
    candidate_count: int
    submitted_count: int  # candidates who submitted an attempt
    pending_grading_count: int  # attempts waiting for a grade
    results_published: bool
    updated_at: datetime


class AuthoringExamCounts(ApiModel):
    all: int
    draft: int
    upcoming: int
    ongoing: int
    ended: int
    archived: int


class AuthoringExamStats(ApiModel):
    """Above the list, whatever its filters."""

    ongoing_count: int
    upcoming_count: int
    next_open_at: datetime | None
    pending_answer_count: int
    unpublished_results_count: int  # ended, someone took them, scores not published


class AuthoringExamsPage(ApiModel):
    items: list[AuthoringExamRow]
    page: PageInfo
    total_count: int
    counts: AuthoringExamCounts
    stats: AuthoringExamStats


class ExamFixedQuestion(ApiModel):
    question_id: uuid.UUID
    points: float
    stem: str
    type: QuestionType
    difficulty: QuestionDifficulty
    usable: bool  # APPROVED and for exams


class ExamRuleOut(ApiModel):
    topic_id: uuid.UUID
    topic_name: str
    difficulty: QuestionDifficulty | None
    question_count: int
    points_each: float
    available: int  # besides the fixed questions, and at worst what earlier rules take
    missing: int


class ExamCourseTarget(ApiModel):
    id: uuid.UUID
    title: str
    candidate_count: int


class ExamDepartmentTarget(ApiModel):
    id: uuid.UUID
    name: str
    candidate_count: int  # with the departments below


class ExamGroupTarget(ApiModel):
    id: uuid.UUID
    name: str
    type: str  # STATIC | DYNAMIC
    candidate_count: int  # a dynamic group's members now


class ExamPerson(ApiModel):
    id: uuid.UUID
    full_name: str
    email: str
    department_name: str | None


class ExamTargets(ApiModel):
    courses: list[ExamCourseTarget]
    departments: list[ExamDepartmentTarget]
    groups: list[ExamGroupTarget]
    people: list[ExamPerson]


class SebConfigInfo(ApiModel):
    source: SebConfigSource
    config_key: str
    created_at: datetime


class ExamIssueCode(StrEnum):
    """Why the exam cannot be published yet."""

    NO_QUESTIONS = "NO_QUESTIONS"
    QUESTION_NOT_USABLE = "QUESTION_NOT_USABLE"
    NOT_ENOUGH_QUESTIONS = "NOT_ENOUGH_QUESTIONS"
    NO_POINTS = "NO_POINTS"
    NO_CANDIDATES = "NO_CANDIDATES"
    CLOSE_IN_PAST = "CLOSE_IN_PAST"


class ExamIssue(ApiModel):
    code: ExamIssueCode
    field: str  # fixed.0, rules.2, assignees, closeAt


class AuthoringExam(ApiModel):
    id: uuid.UUID
    title: str
    description: str | None
    cover_url: str | None  # its own
    course_cover_url: str | None  # shown while it has none
    course: ExamCourseRef | None
    state: AuthoringExamState
    open_at: datetime | None
    close_at: datetime | None
    duration_minutes: int
    max_attempts: int
    grading_method: ExamGradingMethod
    pass_score_pct: float
    shuffle_questions: bool
    shuffle_options: bool
    publish_on_submit: bool
    results_published_at: datetime | None
    review_mode: ReviewMode
    review_show_correctness: bool
    review_show_answer: bool
    review_show_explanation: bool
    require_seb: bool
    seb_config: SebConfigInfo | None
    seb_browser_exam_keys: list[str]
    seb_quit_url: str | None
    issues_certificate: bool
    certificate_validity_months: int | None
    published_at: datetime | None
    updated_at: datetime
    fixed: list[ExamFixedQuestion]
    rules: list[ExamRuleOut]
    question_count: int
    total_points: float
    targets: ExamTargets
    candidate_count: int
    attempt_count: int
    pending_grading_count: int
    is_final_exam: bool  # of its course
    can_delete: bool
    # OWNER: sets the exam up and publishes its results; INSTRUCTOR: writes its paper and
    # grades it (22/12/2026).
    my_role: CourseRole
    # Of an exam of a course: the course's, changed there. Of another: its own.
    instructors: list[AuthoringInstructor]
    issues: list[ExamIssue]


class ExamTopicSource(ApiModel):
    """A topic to draw from, with its usable questions by difficulty."""

    id: uuid.UUID
    name: str
    easy: int
    medium: int
    hard: int


class ExamQuestionSources(ApiModel):
    """The topics of the exam's bank: its course's, or its own without a course."""

    items: list[ExamTopicSource]


class ExamPeople(ApiModel):
    items: list[ExamPerson]


# ---------- Attempts and grading


class CandidateState(StrEnum):
    PENDING_GRADING = "PENDING_GRADING"
    IN_PROGRESS = "IN_PROGRESS"
    GRADED = "GRADED"
    NOT_STARTED = "NOT_STARTED"


class ExamAttemptSummary(ApiModel):
    id: uuid.UUID
    attempt_no: int
    status: ExamAttemptStatus
    started_at: datetime
    submitted_at: datetime | None
    auto_submitted: bool
    score: float | None
    max_score: float | None
    passed: bool | None


class ExamCandidateRow(ApiModel):
    user: ExamPerson
    state: CandidateState
    max_attempts: int  # extra ones included
    extra_attempts: int
    extra_minutes: int
    override_reason: str | None
    # By the grading method of the exam, over the graded attempts.
    score: float | None
    max_score: float | None
    passed: bool | None
    attempts: list[ExamAttemptSummary]
    # The one the row is about, when listed per attempt; `state` is then its own.
    attempt: ExamAttemptSummary | None = None


class CandidateCounts(ApiModel):
    all: int
    pending_grading: int
    in_progress: int
    graded: int
    not_started: int


class ExamAttemptStats(ApiModel):
    submitted_count: int  # candidates
    pending_answer_count: int
    average_pct: float | None
    passed_pct: float | None


class ExamCandidatesPage(ApiModel):
    items: list[ExamCandidateRow]
    page: PageInfo
    total_count: int
    counts: CandidateCounts
    stats: ExamAttemptStats
    first_pending_attempt_id: uuid.UUID | None


class GradingQuestion(ApiModel):
    """One question of an attempt with everything: the instructor's side only."""

    position: int
    question: ExamQuestion
    response: ExamResponse | None
    points: float
    waiting: bool  # for a first grade
    score: float | None
    auto_score: float | None
    is_correct: bool | None
    correct_keys: list[str] | None
    accepted_answers: list[str] | None
    explanation: str | None
    graded_by: str | None
    graded_at: datetime | None
    grade_reason: str | None


class GradingAttempt(ApiModel):
    attempt: ExamAttemptSummary
    exam_id: uuid.UUID
    exam_title: str
    pass_score_pct: float
    results_published: bool
    user: ExamPerson
    questions: list[GradingQuestion]
    waiting_count: int
    # The next one with an answer waiting, whoever took it.
    next_pending_attempt_id: uuid.UUID | None
