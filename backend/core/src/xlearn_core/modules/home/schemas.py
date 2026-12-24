"""The home page of each space (openapi/paths/home.yaml)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum

from xlearn_core.common.db.models.content import LessonType
from xlearn_core.common.schemas import ApiModel
from xlearn_core.modules.courses.schemas import CourseCard
from xlearn_core.modules.exams.authoring_schemas import AuthoringExamState
from xlearn_core.modules.exams.schemas import MyExamRow
from xlearn_core.modules.learning.schemas import EnrollmentRow, MyCertificateRow
from xlearn_core.modules.reports.schemas import LearnerStates

# ---------- Learning


class HomeLesson(ApiModel):
    id: uuid.UUID
    title: str
    type: LessonType
    estimated_minutes: int | None


class HomeResume(ApiModel):
    """The course studied last, and the lesson to go on with."""

    enrollment: EnrollmentRow
    lesson: HomeLesson | None


class HomeExam(MyExamRow):
    taking: bool  # an attempt is in progress: go back to it


class LearnerHome(ApiModel):
    resume: HomeResume | None
    todo: list[EnrollmentRow]  # not completed, without ``resume``; the most urgent first
    todo_count: int
    overdue: int  # ``resume`` included in both
    due_soon: int
    exams: list[HomeExam]  # that can be taken now, then upcoming
    certificates: list[MyCertificateRow]
    certificate_count: int
    expiring_certificates: int
    suggestions: list[CourseCard]  # the newest open to self-enrolment, not joined


# ---------- Teaching


class TeachingTaskKind(StrEnum):
    """In the order they are listed."""

    APPROVE_COURSE = "APPROVE_COURSE"  # a request to publish waits for the owner
    GRADE_EXAM = "GRADE_EXAM"  # attempts waiting to be graded by hand
    REQUEST_REJECTED = "REQUEST_REJECTED"  # the user's own request, nothing sent since
    PUBLISH_RESULTS = "PUBLISH_RESULTS"  # over, all graded, scores not published
    PUBLISH_CHANGES = "PUBLISH_CHANGES"  # learners do not have the latest edits


class TeachingTask(ApiModel):
    kind: TeachingTaskKind
    id: uuid.UUID  # of the course, or of the exam
    title: str
    count: int | None  # attempts, for exams
    person: str | None  # who asks, or who rejected
    at: datetime | None
    is_owner: bool


class TeachingCourse(ApiModel):
    id: uuid.UUID
    title: str
    code: str
    learners: int
    states: LearnerStates


class TeachingExam(ApiModel):
    id: uuid.UUID
    title: str
    course_code: str | None
    state: AuthoringExamState
    open_at: datetime | None
    close_at: datetime | None
    candidates: int
    submitted: int  # candidates who handed in at least once


class TeachingHome(ApiModel):
    published: int
    drafts: int
    tasks: list[TeachingTask]
    task_count: int
    courses: list[TeachingCourse]  # published, with learners; the most overdue first
    exams: list[TeachingExam]  # ongoing, then upcoming


# ---------- Admin


class AccountFigures(ApiModel):
    active: int
    disabled: int
    # Active accounts:
    learners_only: int
    instructors: int
    training_managers: int
    admins: int
    no_department: int
    never_signed_in: int


class LoginDay(ApiModel):
    """A calendar day in Vietnam."""

    day: date
    users: int  # different people who signed in
    failed: int  # attempts refused, whatever the reason


class LockedAccount(ApiModel):
    """Too many wrong passwords; opens again by itself."""

    user_id: uuid.UUID
    full_name: str
    seconds_left: int


class AdminActivity(ApiModel):
    id: uuid.UUID
    at: datetime
    actor_name: str | None
    action: str  # as in ops.audit_logs: user.create, department.update…
    entity_type: str
    entity_id: uuid.UUID | None
    subject: str | None  # the name of what was changed, or of the imported file


class AdminOverview(ApiModel):
    accounts: AccountFigures
    logins: list[LoginDay]  # the last 14 days, today last
    locked: list[LockedAccount]
    certificate_layout_set: bool
    activity: list[AdminActivity]
    generated_at: datetime
