"""Importing questions from a file (UC-19 3a). The browser turns the Excel or CSV file into rows
of text; what they mean is decided here, once for the check and once more when confirming."""

from __future__ import annotations

import re
import uuid

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.bank import (
    QuestionDifficulty,
    QuestionSource,
    QuestionType,
    QuestionUsage,
)
from xlearn_core.common.managed_courses import managed_course
from xlearn_core.common.question_content import QuestionContent, problem_of
from xlearn_core.common.question_grading import CHOICE_TYPES, KEYS, normalize
from xlearn_core.modules.questions import repository, service
from xlearn_core.modules.questions.schemas import (
    ImportRow,
    ImportRowError,
    QuestionImportInput,
    QuestionImportResult,
    QuestionInput,
)

# As the template writes them, and the names of the enums.
_TYPES = {
    "1 dap an": QuestionType.SINGLE,
    "mot dap an": QuestionType.SINGLE,
    "nhieu dap an": QuestionType.MULTI,
    "dung/sai": QuestionType.TRUE_FALSE,
    "dung / sai": QuestionType.TRUE_FALSE,
    "dien tu": QuestionType.FILL,
    "tu luan ngan": QuestionType.SHORT_TEXT,
    **{t.value.casefold(): t for t in QuestionType},
}
_DIFFICULTIES = {
    "": QuestionDifficulty.MEDIUM,
    "de": QuestionDifficulty.EASY,
    "trung binh": QuestionDifficulty.MEDIUM,
    "kho": QuestionDifficulty.HARD,
    **{d.value.casefold(): d for d in QuestionDifficulty},
}
_USAGES = {
    "": QuestionUsage.PRACTICE,
    "luyen tap": QuestionUsage.PRACTICE,
    "ky thi": QuestionUsage.EXAM,
    "ca hai": QuestionUsage.BOTH,
    **{u.value.casefold(): u for u in QuestionUsage},
}
_TRUE_FALSE = ["Đúng", "Sai"]


class _Refused(Exception):
    def __init__(self, field: str, code: str, value: str | None = None) -> None:
        super().__init__(field, code)
        self.field, self.code, self.value = field, code, value


async def import_questions(
    db: AsyncSession,
    user: CurrentUser,
    course_id: uuid.UUID,
    data: QuestionImportInput,
    *,
    dry_run: bool,
) -> QuestionImportResult:
    """Writes the rows that can be used and leaves the others out; a dry run writes nothing."""
    await managed_course(db, user, course_id)
    topics = {normalize(t.name): t.id for t in await repository.list_topics(db, course_id)}
    valid: list[QuestionInput] = []
    errors: list[ImportRowError] = []
    for row in data.rows:
        try:
            valid.append(_read(row, topics, data.approve))
        except _Refused as why:
            errors.append(
                ImportRowError(row=row.row, field=why.field, code=why.code, value=why.value)
            )
    if not dry_run:
        for question in valid:
            await service.add_question(db, user.user_id, course_id, question, QuestionSource.IMPORT)
        await db.commit()
    return QuestionImportResult(
        valid_count=len(valid),
        error_count=len(errors),
        errors=errors,
        created_count=0 if dry_run else len(valid),
    )


def _read(row: ImportRow, topics: dict[str, uuid.UUID], approve: bool) -> QuestionInput:
    """The question of a row, or the first thing wrong with it."""
    qtype = _TYPES.get(normalize(row.type))
    if qtype is None:
        raise _Refused("type", "UNKNOWN" if row.type else "REQUIRED", row.type or None)
    if not row.stem:
        raise _Refused("stem", "REQUIRED")
    difficulty = _DIFFICULTIES.get(normalize(row.difficulty))
    if difficulty is None:
        raise _Refused("difficulty", "UNKNOWN", row.difficulty)
    usage = _USAGES.get(normalize(row.usage))
    if usage is None:
        raise _Refused("usage", "UNKNOWN", row.usage)
    topic_ids = []
    for name in filter(None, (part.strip() for part in row.topic.split(";"))):
        topic_id = topics.get(normalize(name))
        if topic_id is None:
            raise _Refused("topic", "NOT_FOUND", name)
        topic_ids.append(topic_id)

    asked = _choices(row, qtype) if qtype in CHOICE_TYPES else _accepted(row)
    try:
        content = QuestionContent.model_validate(
            {"stem": row.stem, "explanation": row.explanation or None, **asked}
        )
    except ValidationError as exc:
        where = exc.errors()[0]["loc"]
        field = str(where[0]) if where else "options"
        raise _Refused("answer" if field == "acceptedAnswers" else field, "INVALID") from exc
    if code := problem_of(qtype, content):
        raise _Refused("options" if code == "OPTION_COUNT" else "answer", code)
    return QuestionInput(
        type=qtype,
        usage=usage,
        difficulty=difficulty,
        topic_ids=topic_ids[:20],
        content=content,
        approve=approve,
    )


def _choices(row: ImportRow, qtype: QuestionType) -> dict[str, object]:
    """The answer column holds letters: "B" or "A, C, D"; for true/false also "Đúng" or "Sai"."""
    texts = row.options
    if qtype == QuestionType.TRUE_FALSE and not any(texts):
        texts = _TRUE_FALSE
    if not row.answer:
        raise _Refused("answer", "REQUIRED")
    plain = [normalize(text) for text in texts]
    right: set[int] = set()
    if qtype == QuestionType.TRUE_FALSE and normalize(row.answer) in plain:
        right.add(plain.index(normalize(row.answer)))
    else:
        for part in filter(None, re.split(r"[\s,;]+", row.answer.upper())):
            index = KEYS.find(part) if len(part) == 1 else -1
            if not 0 <= index < len(texts) or not texts[index]:
                raise _Refused("answer", "NOT_AN_OPTION", part)
            right.add(index)
    return {
        "options": [
            {"id": f"o{i}", "text": text, "isCorrect": i in right}
            for i, text in enumerate(texts)
            if text
        ]
    }


def _accepted(row: ImportRow) -> dict[str, object]:
    """The answer column holds every accepted answer, separated by semicolons."""
    if any(row.options):
        raise _Refused("options", "OPTIONS_NOT_ALLOWED")
    answers = [part.strip() for part in row.answer.split(";")]
    return {"acceptedAnswers": list(dict.fromkeys(filter(None, answers)))}
