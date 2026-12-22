"""Request/response models for tag Question Bank (openapi/paths/question-bank.yaml)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import AfterValidator, ConfigDict, Field, StringConstraints, model_validator

from xlearn_core.common.db.models.bank import (
    QuestionDifficulty,
    QuestionSource,
    QuestionStatus,
    QuestionType,
    QuestionUsage,
)
from xlearn_core.common.pagination import PageInfo
from xlearn_core.common.question_content import QuestionContent
from xlearn_core.common.question_uses import QuestionUse
from xlearn_core.common.schemas import ApiModel, storable

MAX_IMPORT_ROWS = 500

# ---------- Topics


class TopicInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
        AfterValidator(storable),
    ]


class TopicRef(ApiModel):
    id: uuid.UUID
    name: str


class TopicOut(TopicRef):
    question_count: int
    approved_count: int


# ---------- Questions


class QuestionRow(ApiModel):
    id: uuid.UUID
    type: QuestionType
    status: QuestionStatus
    source: QuestionSource
    usage: QuestionUsage
    difficulty: QuestionDifficulty
    stem: str
    topics: list[TopicRef]
    answer_count: int  # how many times it was answered, whatever the version
    correct_pct: float | None  # None until it has been answered
    updated_at: datetime


class QuestionStatusCounts(ApiModel):
    all: int
    draft: int
    approved: int
    rejected: int
    retired: int


class QuestionsPage(ApiModel):
    items: list[QuestionRow]
    page: PageInfo
    total_count: int
    counts: QuestionStatusCounts


class QuestionDetail(QuestionRow):
    # Its bank: a course's, or that of an exam without a course.
    course_id: uuid.UUID | None
    exam_id: uuid.UUID | None
    content: QuestionContent
    version_no: int
    uses: list[QuestionUse]


class QuestionVersionOut(ApiModel):
    id: uuid.UUID
    version_no: int
    content: QuestionContent
    created_by_name: str | None
    created_at: datetime


class QuestionInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    type: QuestionType
    usage: QuestionUsage
    difficulty: QuestionDifficulty
    topic_ids: list[uuid.UUID] = Field(default=[], max_length=20)
    content: QuestionContent
    approve: bool = False


class QuestionPatch(ApiModel):
    """Only the fields sent change. Another content makes a new version."""

    model_config = ConfigDict(extra="forbid")

    usage: QuestionUsage | None = None
    difficulty: QuestionDifficulty | None = None
    topic_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)
    content: QuestionContent | None = None

    @model_validator(mode="after")
    def _no_nulls(self) -> Self:
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class QuestionStatusInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    status: QuestionStatus

    @model_validator(mode="after")
    def _not_rejected(self) -> Self:
        if self.status == QuestionStatus.REJECTED:
            raise ValueError("only questions written by the AI are rejected")
        return self


# ---------- Importing

Cell = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=5000), AfterValidator(storable)
]


class ImportRow(ApiModel):
    """A line of the file, as text: the server reads what it means."""

    model_config = ConfigDict(extra="forbid")

    row: int = Field(ge=1, le=100_000)  # as the file numbers it
    type: Cell = ""
    stem: Cell = ""
    options: list[Cell] = Field(default=[], max_length=8)  # columns A to H
    answer: Cell = ""
    explanation: Cell = ""
    topic: Cell = ""
    difficulty: Cell = ""
    usage: Cell = ""


class QuestionImportInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[ImportRow] = Field(min_length=1, max_length=MAX_IMPORT_ROWS)
    approve: bool = False


class ImportRowError(ApiModel):
    row: int
    field: str
    code: str
    value: str | None = None  # what the file has there


class QuestionImportResult(ApiModel):
    valid_count: int
    error_count: int
    errors: list[ImportRowError]
    created_count: int  # 0 for the check
