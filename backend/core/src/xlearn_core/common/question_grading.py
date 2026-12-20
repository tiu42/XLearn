"""Grading one answer automatically, shared by quizzes, in-video questions and exams (UC-05,
UC-08, UC-11). Pure functions, no database, nothing related to AI."""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from typing import Any

from xlearn_core.common.db.models.bank import QuestionType

# Option keys as shown, after shuffling. A question has at most 8 options.
KEYS = "ABCDEFGH"
TEXT_TYPES = frozenset({QuestionType.FILL, QuestionType.SHORT_TEXT})
CHOICE_TYPES = frozenset({QuestionType.SINGLE, QuestionType.MULTI, QuestionType.TRUE_FALSE})
SHUFFLED_TYPES = frozenset({QuestionType.SINGLE, QuestionType.MULTI})  # not Đúng / Sai


def normalize(text: str) -> str:
    """Without accents, case or extra spaces (7.4 accepted_answers): "Đúng  vậy" → "dung vay"."""
    text = text.replace("đ", "d").replace("Đ", "D")
    bare = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return " ".join(bare.casefold().split())


def correct_keys(option_order: Sequence[str], options: Sequence[dict[str, Any]]) -> list[str]:
    """The keys of the right options, as this attempt shows them."""
    right = {option["id"] for option in options if option.get("is_correct")}
    return [KEYS[i] for i, option_id in enumerate(option_order) if option_id in right]


def text_matches(answer: str, accepted_answers: Sequence[str] | None) -> bool:
    normalized = normalize(answer)
    return bool(normalized) and normalized in {normalize(a) for a in accepted_answers or ()}


def is_correct(
    qtype: QuestionType,
    option_order: Sequence[str] | None,
    options: Sequence[dict[str, Any]] | None,
    accepted_answers: Sequence[str] | None,
    response: dict[str, Any] | None,
) -> bool:
    """MULTI counts only when the chosen set is exactly the right one: no partial credit.
    A text answer counts when it matches an accepted answer (SHORT_TEXT that does not match
    waits for the instructor in an exam; the caller decides that)."""
    if not response:
        return False
    if qtype in TEXT_TYPES:
        return text_matches(response.get("textAnswer") or "", accepted_answers)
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
