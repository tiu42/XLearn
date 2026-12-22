"""What a question of the bank asks, for every type (UC-19 step 3). The rules an in-video
question shares are in draft_checkpoints.py. Shared by the Questions module (editing, importing)
and the ones that show a question to its instructor."""

from __future__ import annotations

from typing import Annotated, Any, Self

from pydantic import AfterValidator, ConfigDict, Field, StringConstraints, model_validator

from xlearn_core.common.db.models.bank import QuestionType, QuestionVersion
from xlearn_core.common.draft_checkpoints import CheckpointOption, Paragraph
from xlearn_core.common.question_grading import CHOICE_TYPES, KEYS
from xlearn_core.common.schemas import ApiModel, storable

MAX_ACCEPTED = 20

AcceptedAnswer = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    AfterValidator(storable),
]


class QuestionContent(ApiModel):
    """Options for SINGLE, MULTI and TRUE_FALSE; accepted answers for FILL, and for SHORT_TEXT
    where they are optional: whatever matches none is graded by hand."""

    model_config = ConfigDict(extra="forbid")

    stem: Paragraph
    options: list[CheckpointOption] = Field(default=[], max_length=len(KEYS))
    accepted_answers: list[AcceptedAnswer] = Field(default=[], max_length=MAX_ACCEPTED)
    explanation: Paragraph | None = None

    @model_validator(mode="after")
    def _ids_differ(self) -> Self:
        if len({option.id for option in self.options}) < len(self.options):
            raise ValueError("option ids must differ")
        return self


def problem_of(qtype: QuestionType, content: QuestionContent) -> str | None:
    """Why the question could not be graded; None when it can."""
    right = sum(option.is_correct for option in content.options)
    if qtype not in CHOICE_TYPES:
        if content.options:
            return "OPTIONS_NOT_ALLOWED"
        return (
            "ANSWER_REQUIRED"
            if qtype == QuestionType.FILL and not content.accepted_answers
            else None
        )
    if content.accepted_answers:
        return "ACCEPTED_ANSWERS_NOT_ALLOWED"
    if len(content.options) < 2 or (qtype == QuestionType.TRUE_FALSE and len(content.options) != 2):
        return "OPTION_COUNT"
    if qtype == QuestionType.MULTI:
        return "NEEDS_TWO_RIGHT_OPTIONS" if right < 2 else None
    return "NEEDS_ONE_RIGHT_OPTION" if right != 1 else None


def columns_of(content: QuestionContent) -> dict[str, Any]:
    """As a row of bank.question_versions holds it."""
    return {
        "stem": content.stem,
        "options": [option.model_dump() for option in content.options] or None,
        "accepted_answers": content.accepted_answers or None,
        "explanation": content.explanation,
    }


def content_of_version(version: QuestionVersion) -> QuestionContent:
    """As the bank has it, which may break rules newer than the question: not validated."""
    return QuestionContent.model_construct(
        stem=version.stem,
        options=[
            CheckpointOption.model_construct(
                id=str(option["id"]), text=option["text"], is_correct=bool(option["is_correct"])
            )
            for option in version.options or ()
        ],
        accepted_answers=list(version.accepted_answers or ()),
        explanation=version.explanation,
    )
