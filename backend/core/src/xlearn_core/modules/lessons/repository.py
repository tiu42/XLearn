"""Data access for the Lessons module (content.lesson_revisions, slide_decks, slides)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import (
    LessonRevision,
    MediaAsset,
    Slide,
    SlideDeck,
    SlideDeckStatus,
)
from xlearn_core.common.slide_decks import has_slides, newest_first


async def find_revision(db: AsyncSession, revision_id: uuid.UUID) -> LessonRevision | None:
    return await db.get(LessonRevision, revision_id)


async def list_accepted_slides(db: AsyncSession, lesson_id: uuid.UUID) -> Sequence[Row[Slide, str]]:
    """Each slide and the storage key of its image."""
    accepted = select(SlideDeck.id).where(
        SlideDeck.lesson_id == lesson_id, SlideDeck.status == SlideDeckStatus.ACCEPTED
    )
    return await list_slides(db, await db.scalar(accepted))


async def list_preview_slides(db: AsyncSession, lesson_id: uuid.UUID) -> Sequence[Row[Slide, str]]:
    """The file waiting for publishing once it has pages, else the accepted deck, or the newest
    draft of a lesson without one."""
    deck = (
        select(SlideDeck.id)
        .where(
            SlideDeck.lesson_id == lesson_id,
            SlideDeck.status != SlideDeckStatus.SUPERSEDED,
            has_slides,
        )
        .order_by(*newest_first)
        .limit(1)
    )
    return await list_slides(db, await db.scalar(deck))


async def list_slides(db: AsyncSession, deck_id: uuid.UUID | None) -> Sequence[Row[Slide, str]]:
    if deck_id is None:
        return []
    rows = await db.execute(
        select(Slide, MediaAsset.storage_key)
        .join(MediaAsset, MediaAsset.id == Slide.image_media_asset_id)
        .where(Slide.deck_id == deck_id)
        .order_by(Slide.position)
    )
    return rows.all()
