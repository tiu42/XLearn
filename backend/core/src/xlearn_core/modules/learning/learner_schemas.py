"""Request/response models for the learners of a course (UC-15 step 7, learning.yaml)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import ConfigDict, Field, StringConstraints, model_validator

from xlearn_core.common.db.models.learning import EnrollmentStatus, EnrollmentType
from xlearn_core.common.due import DueState
from xlearn_core.common.pagination import PageInfo
from xlearn_core.common.schemas import ApiModel

MAX_PEOPLE = 2000
MAX_DEPARTMENTS = 50


class LearnerState(StrEnum):
    """The learner list by state. ACTIVE = NOT_STARTED + IN_PROGRESS + OVERDUE, which never
    overlap (common/learner_states.py)."""

    ACTIVE = "ACTIVE"
    NOT_STARTED = "NOT_STARTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    OVERDUE = "OVERDUE"
    REMOVED = "REMOVED"


class CourseLearner(ApiModel):
    enrollment_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    department_name: str | None
    type: EnrollmentType
    status: EnrollmentStatus
    progress_pct: float = Field(ge=0, le=100)
    due_date: date | None
    due_state: DueState
    not_started: bool  # no lesson opened yet
    enrolled_at: datetime
    completed_at: datetime | None
    removed_at: datetime | None
    removed_reason: str | None


class LearnerStateCounts(ApiModel):
    all: int  # without the removed ones
    active: int
    active_assigned: int
    not_started: int
    in_progress: int
    completed: int
    overdue: int
    removed: int


class CourseLearnersPage(ApiModel):
    items: list[CourseLearner]
    page: PageInfo
    total_count: int
    counts: LearnerStateCounts
    stats: LearnerStateCounts


class AssignableUser(ApiModel):
    id: uuid.UUID
    full_name: str
    email: str
    department_name: str | None
    enrollment_type: EnrollmentType | None
    enrollment_status: EnrollmentStatus | None


class AssignLearnersInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    user_ids: list[uuid.UUID] = Field(default=[], max_length=MAX_PEOPLE)
    # Emails or employee codes, read from an Excel file by the web.
    identifiers: list[Annotated[str, StringConstraints(max_length=200)]] = Field(
        default=[], max_length=MAX_PEOPLE
    )
    department_ids: list[uuid.UUID] = Field(default=[], max_length=MAX_DEPARTMENTS)
    include_sub_departments: bool = True
    # User groups (UC-22): their members now; later members of a dynamic group wait for the
    # newcomer item, like departments.
    group_ids: list[uuid.UUID] = Field(default=[], max_length=MAX_DEPARTMENTS)
    due_date: date | None = None

    @model_validator(mode="after")
    def _someone(self) -> Self:
        if not (self.user_ids or self.identifiers or self.department_ids or self.group_ids):
            raise ValueError("choose someone to assign")
        return self


class SkipReason(StrEnum):
    ALREADY_ASSIGNED = "ALREADY_ASSIGNED"
    USER_DISABLED = "USER_DISABLED"


class SkippedUser(ApiModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    identifier: str | None  # as written in the file
    reason: SkipReason


class AssignLearnersResult(ApiModel):
    """What was done, or for the preview what would be."""

    assigned: int  # created + converted + restored
    created: int
    converted: int
    restored: int
    skipped: list[SkippedUser]
    unmatched: list[str]


class DueDateInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    due_date: date | None


class RemoveLearnerInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=3, max_length=500, pattern=r"^[^\x00]*$"
        ),
    ]
