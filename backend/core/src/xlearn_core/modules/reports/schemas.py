from __future__ import annotations

import enum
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


class OverviewStats(ApiModel):
    learners: int
    assigned: int
    self_enrolled: int
    completed: int
    completed_pct: float
    quiz_average: float | None  # 0–10 over submitted attempts
    quiz_count: int
    quiz_attempts: int
    exam_graded: int  # learners with a graded attempt
    exam_passed_pct: float | None


class LessonRate(ApiModel):
    lesson_id: uuid.UUID
    title: str
    type: LessonType
    completed: int
    completed_pct: float


class TopicRate(ApiModel):
    topic_id: uuid.UUID
    name: str
    answers: int
    correct_pct: float


class HardQuestion(ApiModel):
    question_id: uuid.UUID
    stem: str
    source: AttemptSource
    lesson_id: uuid.UUID
    lesson_title: str
    at_ms: int | None  # in-video questions
    answers: int
    wrong_pct: float
    skipped_pct: float


class ShortQuiz(ApiModel):
    """UC-21 2b: attempts drawn with fewer questions than the quiz asks for."""

    lesson_id: uuid.UUID
    title: str
    attempts: int


class CourseOverview(ApiModel):
    stats: OverviewStats
    lessons: list[LessonRate]
    topics: list[TopicRate]
    questions: list[HardQuestion]
    warnings: list[ShortQuiz]
    generated_at: datetime


class ComplianceState(enum.StrEnum):
    OVERDUE = "OVERDUE"
    NOT_COMPLETED = "NOT_COMPLETED"  # overdue ones included
    COMPLETED = "COMPLETED"


class ComplianceStats(ApiModel):
    assigned: int
    with_due: int
    without_due: int
    completed: int
    on_track: int  # not completed, not overdue
    overdue: int
    nearest_due: date | None


class DepartmentRate(ApiModel):
    department_id: uuid.UUID | None
    name: str | None
    assigned: int
    completed_pct: float


class ComplianceCounts(ApiModel):
    overdue: int
    not_completed: int
    completed: int


class ComplianceRow(ApiModel):
    enrollment_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    department_name: str | None
    due_date: date | None
    overdue_days: int | None
    progress_pct: float
    completed_at: datetime | None


class ComplianceReport(ApiModel):
    stats: ComplianceStats
    departments: list[DepartmentRate]
    counts: ComplianceCounts
    items: list[ComplianceRow]
    total_count: int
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
