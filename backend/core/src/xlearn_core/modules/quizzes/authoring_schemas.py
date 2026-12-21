"""A quiz in the lesson editor (UC-16 step 3, openapi/paths/quizzes.yaml). It is sent back as
``common.draft_quiz.QuizDraft``."""

from __future__ import annotations

import uuid

from xlearn_core.common.db.models.bank import QuestionType
from xlearn_core.common.draft_quiz import DraftSlot, QuizSettings
from xlearn_core.common.schemas import ApiModel


class SlotQuestion(ApiModel):
    type: QuestionType
    stem: str


class AuthoringSlot(DraftSlot):
    question: SlotQuestion | None  # of a fixed question
    topic_name: str | None  # of one drawn at random
    is_usable: bool  # False: the question was retired since, so attempts go without it


class ShortTopic(ApiModel):
    """Attempts would get fewer questions than asked for (UC-16 3c)."""

    topic_id: uuid.UUID
    topic_name: str
    needed: int
    available: int


class AuthoringQuiz(ApiModel):
    settings: QuizSettings
    slots: list[AuthoringSlot]
    total_points: float
    attempt_count: int  # the questions are locked once there is one
    attempt_user_count: int
    short_topics: list[ShortTopic]
