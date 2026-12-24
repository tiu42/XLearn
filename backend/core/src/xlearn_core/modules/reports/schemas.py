from __future__ import annotations

import uuid
from datetime import date, datetime

from xlearn_core.common.db.models.content import LessonType
from xlearn_core.common.db.models.exam import ExamAttemptStatus
from xlearn_core.common.db.models.learning import (
    AttemptSource,
    EnrollmentStatus,
    EnrollmentType,
    ProgressStatus,
    QuizAttemptStatus,
)
from xlearn_core.common.schemas import ApiModel


class LearnerStates(ApiModel):
    """Everyone counted is in exactly one (common/learner_states.py)."""

    completed: int
    in_progress: int
    not_started: int
    overdue: int


class DepartmentLine(ApiModel):
    """The people of one department, not of those below it."""

    department_id: uuid.UUID | None
    name: str | None
    learners: int
    completed: int
    completed_pct: float
    overdue: int


class StuckLesson(ApiModel):
    lesson_id: uuid.UUID
    title: str
    type: LessonType
    learners: int  # who started the course and have this lesson to do next


class HardQuestion(ApiModel):
    question_id: uuid.UUID
    stem: str
    source: AttemptSource
    lesson_id: uuid.UUID
    lesson_title: str
    at_ms: int | None  # in-video questions
    answers: int  # skipped ones left out
    wrong_pct: float


class ShortQuiz(ApiModel):
    """UC-21 2b: attempts drawn with fewer questions than the quiz asks for."""

    lesson_id: uuid.UUID
    title: str
    attempts: int


class CourseReport(ApiModel):
    learners: int
    states: LearnerStates
    departments: list[DepartmentLine]  # the slowest first
    stuck_lessons: list[StuckLesson]
    questions: list[HardQuestion]
    warnings: list[ShortQuiz]
    generated_at: datetime


class LearnerInfo(ApiModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    employee_code: str | None
    department_name: str | None


class LearnerEnrollment(ApiModel):
    enrollment_id: uuid.UUID
    type: EnrollmentType
    status: EnrollmentStatus
    enrolled_at: datetime
    due_date: date | None
    overdue_days: int | None
    completed_at: datetime | None
    progress_pct: float
    required_done: int
    required_total: int


class QuizAttemptLine(ApiModel):
    attempt_no: int
    status: QuizAttemptStatus
    score: float | None
    max_score: float
    passed: bool | None


class CheckpointResult(ApiModel):
    correct: int
    total: int


class LessonLine(ApiModel):
    lesson_id: uuid.UUID
    title: str
    type: LessonType
    is_required: bool
    status: ProgressStatus
    completed_at: datetime | None
    last_at: datetime | None
    checkpoints: CheckpointResult | None
    quiz_attempts: list[QuizAttemptLine]


class ExamAttemptLine(ApiModel):
    attempt_id: uuid.UUID
    attempt_no: int
    status: ExamAttemptStatus
    submitted_at: datetime | None
    score: float | None
    max_score: float | None
    passed: bool | None


class LearnerExam(ApiModel):
    exam_id: uuid.UUID
    title: str
    attempts: list[ExamAttemptLine]


class LearnerCertificate(ApiModel):
    id: uuid.UUID
    title: str
    from_exam: bool
    issued_at: datetime
    expires_at: datetime | None
    state: str  # ACTIVE / EXPIRING / EXPIRED / REVOKED
    revoked_reason: str | None
    can_manage: bool


class LearnerReport(ApiModel):
    learner: LearnerInfo
    enrollment: LearnerEnrollment
    quiz_average: float | None
    lessons: list[LessonLine]
    exams: list[LearnerExam]
    certificates: list[LearnerCertificate]
