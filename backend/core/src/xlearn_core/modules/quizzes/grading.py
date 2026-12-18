"""Automatic grading (UC-08 steps 5–6). Every quiz question is graded here: quizzes have no
manual grading (18/12/2026). Pure functions, no database."""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from xlearn_core.common.db.models.bank import QuestionType
from xlearn_core.common.db.models.content import QuizGradingMethod
from xlearn_core.modules.quizzes.schemas import KEYS

TEXT_TYPES = frozenset({QuestionType.FILL, QuestionType.SHORT_TEXT})
CENT = Decimal("0.01")


def normalize(text: str) -> str:
    """Without accents, case or extra spaces (7.4 accepted_answers): "Đúng  vậy" → "dung vay"."""
    text = text.replace("đ", "d").replace("Đ", "D")
    bare = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return " ".join(bare.casefold().split())


def correct_keys(option_order: Sequence[str], options: Sequence[dict[str, Any]]) -> list[str]:
    """The keys of the right options, as this attempt shows them."""
    right = {option["id"] for option in options if option.get("is_correct")}
    return [KEYS[i] for i, option_id in enumerate(option_order) if option_id in right]


def is_correct(
    qtype: QuestionType,
    option_order: Sequence[str] | None,
    options: Sequence[dict[str, Any]] | None,
    accepted_answers: Sequence[str] | None,
    response: dict[str, Any] | None,
) -> bool:
    """MULTI counts only when the chosen set is exactly the right one: no partial credit.
    SHORT_TEXT never reaches a quiz; if one does, it is graded like FILL."""
    if not response:
        return False
    if qtype in TEXT_TYPES:
        answer = normalize(response.get("textAnswer") or "")
        return bool(answer) and answer in {normalize(a) for a in accepted_answers or ()}
    chosen = set(response.get("selectedKeys") or ())
    return bool(chosen) and chosen == set(correct_keys(option_order or (), options or ()))


def with_option_ids(
    response: dict[str, Any] | None, option_order: Sequence[str] | None
) -> dict[str, Any] | None:
    """The response as question_attempts keeps it: the keys chosen, and the options they stood
    for, since the order of the options differs between learners."""
    if not response or "selectedKeys" not in response:
        return response
    order = option_order or ()
    keys = response["selectedKeys"] or []
    return {
        **response,
        "optionIds": [order[KEYS.index(k)] for k in keys if KEYS.index(k) < len(order)],
    }


def quiz_grade(method: QuizGradingMethod, scores: Sequence[Decimal]) -> Decimal | None:
    """The grade of the quiz from the scores of the submitted attempts, oldest first."""
    if not scores:
        return None
    if method == QuizGradingMethod.HIGHEST:
        return max(scores)
    if method == QuizGradingMethod.FIRST:
        return scores[0]
    if method == QuizGradingMethod.LAST:
        return scores[-1]
    return (sum(scores, Decimal(0)) / len(scores)).quantize(CENT, ROUND_HALF_UP)
