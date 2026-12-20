"""The grade of a quiz from its attempts (UC-08 step 6). Grading one answer lives in
``common.question_grading``, shared with exams. Pure functions, no database."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from xlearn_core.common.db.models.content import QuizGradingMethod

CENT = Decimal("0.01")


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
