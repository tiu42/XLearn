"""Automatic grading of quiz questions and of the quiz (UC-08 steps 5–6), no database."""

from __future__ import annotations

from decimal import Decimal

import pytest

from xlearn_core.common.db.models.bank import QuestionType
from xlearn_core.common.db.models.content import QuizGradingMethod
from xlearn_core.common.question_grading import correct_keys, is_correct, normalize
from xlearn_core.modules.quizzes.grading import quiz_grade

OPTIONS = [
    {"id": "o1", "text": "Một", "is_correct": True},
    {"id": "o2", "text": "Hai", "is_correct": False},
    {"id": "o3", "text": "Ba", "is_correct": True},
]


def test_normalize_drops_accents_case_and_spaces() -> None:
    assert normalize("  Đường   DÂY nóng ") == "duong day nong"
    assert normalize("Phishing") == normalize("phishing")


def test_correct_keys_follow_the_order_shown() -> None:
    assert correct_keys(["o2", "o3", "o1"], OPTIONS) == ["B", "C"]


@pytest.mark.parametrize(
    ("keys", "expected"),
    [(["A", "C"], True), (["A"], False), (["A", "B", "C"], False), ([], False)],
)
def test_multi_needs_exactly_the_right_set(keys: list[str], expected: bool) -> None:
    order = ["o1", "o2", "o3"]
    response = {"selectedKeys": keys}
    assert is_correct(QuestionType.MULTI, order, OPTIONS, None, response) is expected


def test_no_answer_is_wrong() -> None:
    assert is_correct(QuestionType.SINGLE, ["o1"], OPTIONS, None, None) is False


def test_fill_matches_any_accepted_answer_loosely() -> None:
    accepted = ["Bộ phận CNTT", "IT"]
    assert is_correct(QuestionType.FILL, None, None, accepted, {"textAnswer": "bo phan cntt"})
    assert is_correct(QuestionType.FILL, None, None, accepted, {"textAnswer": " it "})
    assert not is_correct(QuestionType.FILL, None, None, accepted, {"textAnswer": "CNTT"})
    assert not is_correct(QuestionType.FILL, None, None, accepted, {"textAnswer": ""})


@pytest.mark.parametrize(
    ("method", "expected"),
    [
        (QuizGradingMethod.HIGHEST, Decimal("8")),
        (QuizGradingMethod.FIRST, Decimal("4")),
        (QuizGradingMethod.LAST, Decimal("5")),
        (QuizGradingMethod.AVERAGE, Decimal("5.67")),
    ],
)
def test_quiz_grade(method: QuizGradingMethod, expected: Decimal) -> None:
    scores = [Decimal("4"), Decimal("8"), Decimal("5")]
    assert quiz_grade(method, scores) == expected
    assert quiz_grade(method, []) is None
