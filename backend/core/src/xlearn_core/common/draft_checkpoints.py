"""The in-video questions of a lesson as its instructor edits them (UC-16 2b). Shared by the
Lessons module (editing, preview) and the Courses module (outline, duplicating).

``lessons.draft_checkpoints`` is the whole list, waiting for the next publishing; null when there
is nothing newer than the ACTIVE rows of video_checkpoints, which are what learners have. A
question written or changed here stays in the list: learners always get the current version of a
question, so the bank must not have it before (21/12/2026).

Publishing (modules/courses/publishing.py), for each item, makes the question (no
``question_id``) or a new version of it (both), writes the row with the item's id, and marks
REMOVED the rows not in the list.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    model_validator,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.bank import (
    Question,
    QuestionStatus,
    QuestionType,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import CheckpointStatus, Lesson, VideoCheckpoint
from xlearn_core.common.question_grading import KEYS
from xlearn_core.common.schemas import ApiModel, storable
from xlearn_core.common.video_checkpoints import ASKED_TYPES

MAX_CHECKPOINTS = 100

Paragraph = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
    AfterValidator(storable),
]


class CheckpointOption(ApiModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
        AfterValidator(storable),
    ]
    is_correct: bool


class CheckpointContent(ApiModel):
    """What a question asks, as a version of it in the bank."""

    model_config = ConfigDict(extra="forbid")

    type: Literal[QuestionType.SINGLE, QuestionType.MULTI, QuestionType.TRUE_FALSE]
    stem: Paragraph
    options: list[CheckpointOption] = Field(min_length=2, max_length=len(KEYS))
    explanation: Paragraph | None = None

    @model_validator(mode="after")
    def _answerable(self) -> Self:
        right = sum(option.is_correct for option in self.options)
        if right == 0 or (right > 1 and self.type != QuestionType.MULTI):
            raise ValueError("wrong number of right answers")
        if len({option.id for option in self.options}) < len(self.options):
            raise ValueError("option ids must differ")
        if self.type == QuestionType.TRUE_FALSE and len(self.options) != 2:
            raise ValueError("true/false has two options")
        return self


class DraftCheckpoint(ApiModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    at_ms: int = Field(ge=0, le=2**31 - 1)
    show_explanation: bool
    allow_skip: bool
    # Null for a question the bank does not have yet.
    question_id: uuid.UUID | None
    # Null when it is asked as the bank has it.
    question: CheckpointContent | None

    @model_validator(mode="after")
    def _asks_something(self) -> Self:
        if self.question_id is None and self.question is None:
            raise ValueError("a checkpoint needs a question")
        return self


_LIST = TypeAdapter(list[DraftCheckpoint])


def load(lesson: Lesson) -> list[DraftCheckpoint] | None:
    """The draft, or None when there is none."""
    if lesson.draft_checkpoints is None:
        return None
    return _LIST.validate_python(lesson.draft_checkpoints)


def dump(items: list[DraftCheckpoint]) -> list[dict[str, object]]:
    result: list[dict[str, object]] = _LIST.dump_python(items, mode="json")
    return result


async def published(db: AsyncSession, lesson_id: uuid.UUID) -> list[DraftCheckpoint]:
    """What learners have, with the checkpoints hidden for now because their question is retired."""
    rows = await db.scalars(
        select(VideoCheckpoint)
        .join(Lesson, Lesson.id == VideoCheckpoint.lesson_id)
        .join(Question, Question.id == VideoCheckpoint.question_id)
        .where(
            VideoCheckpoint.lesson_id == lesson_id,
            VideoCheckpoint.status == CheckpointStatus.ACTIVE,
            Question.course_id == Lesson.course_id,
            Question.type.in_(ASKED_TYPES),
        )
        .order_by(VideoCheckpoint.at_ms, VideoCheckpoint.id)
    )
    return [
        DraftCheckpoint(
            id=row.id,
            at_ms=row.at_ms,
            show_explanation=row.show_explanation,
            allow_skip=row.allow_skip,
            question_id=row.question_id,
            question=None,
        )
        for row in rows
    ]


async def current(db: AsyncSession, lesson: Lesson) -> list[DraftCheckpoint]:
    """The newest list, in time order."""
    draft = load(lesson)
    return await published(db, lesson.id) if draft is None else draft


async def bank_questions(
    db: AsyncSession, course_id: uuid.UUID, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, tuple[Question, QuestionVersion]]:
    """The questions of the course a checkpoint could ask, with their current version."""
    rows = await db.execute(
        select(Question, QuestionVersion)
        .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
        .where(
            Question.id.in_(ids), Question.course_id == course_id, Question.type.in_(ASKED_TYPES)
        )
    )
    return {question.id: (question, version) for question, version in rows}


def is_usable(question: Question) -> bool:
    """Learners are asked it: approved, and not for exams only."""
    return question.status == QuestionStatus.APPROVED and question.usage != QuestionUsage.EXAM


def content_of(question: Question, version: QuestionVersion) -> CheckpointContent:
    """As the bank has it, which may break rules newer than the question: not validated."""
    return CheckpointContent.model_construct(
        type=question.type,  # type: ignore[arg-type]  # one of ASKED_TYPES
        stem=version.stem,
        options=[
            CheckpointOption.model_construct(
                id=str(option["id"]), text=option["text"], is_correct=bool(option["is_correct"])
            )
            for option in version.options or ()
        ],
        explanation=version.explanation,
    )
