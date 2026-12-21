"""Which slides of a lesson count (UC-16 2d). Shared by the Lessons module (editing, preview) and
the Courses module (outline, duplicating, publishing).

An uploaded file makes a new DRAFT deck, which waits for the next publishing like the draft of a
video; learners keep the ACCEPTED one. Its pages are written by the Content Worker, so a deck may
have none yet. A deck that comes from no file is one the AI wrote (UC-18): it does not replace
anything before someone has accepted it.
"""

from __future__ import annotations

import uuid

from sqlalchemy import ColumnElement, and_, case, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import (
    Lesson,
    LessonType,
    Slide,
    SlideDeck,
    SlideDeckStatus,
)

accepted = SlideDeck.status == SlideDeckStatus.ACCEPTED
uploaded_draft = and_(
    SlideDeck.status == SlideDeckStatus.DRAFT, SlideDeck.source_media_asset_id.is_not(None)
)
# The deck being edited first: the file waiting, what learners have, else the draft of an AI.
newest_first = (case((uploaded_draft, 0), (accepted, 1), else_=2), SlideDeck.version.desc())
has_slides = exists().where(Slide.deck_id == SlideDeck.id).correlate(SlideDeck)


def is_uploaded_draft(deck: SlideDeck) -> bool:
    return deck.status == SlideDeckStatus.DRAFT and deck.source_media_asset_id is not None


def is_publishable(deck: SlideDeck) -> bool:
    return deck.status == SlideDeckStatus.ACCEPTED or is_uploaded_draft(deck)


async def current_deck(db: AsyncSession, lesson_id: uuid.UUID) -> SlideDeck | None:
    """The one being edited, with pages or without."""
    deck: SlideDeck | None = await db.scalar(
        select(SlideDeck)
        .where(SlideDeck.lesson_id == lesson_id, SlideDeck.status != SlideDeckStatus.SUPERSEDED)
        .order_by(*newest_first)
        .limit(1)
        .execution_options(populate_existing=True)
    )
    return deck


async def accepted_deck(db: AsyncSession, lesson_id: uuid.UUID) -> SlideDeck | None:
    """The one learners have."""
    deck: SlideDeck | None = await db.scalar(
        select(SlideDeck).where(SlideDeck.lesson_id == lesson_id, accepted)
    )
    return deck


def waits_for_publishing() -> ColumnElement[bool]:
    """Of a lesson: a new file has been uploaded for it."""
    return and_(
        Lesson.type == LessonType.SLIDES,
        exists().where(SlideDeck.lesson_id == Lesson.id, uploaded_draft).correlate(Lesson),
    )
