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


async def find_revision(db: AsyncSession, revision_id: uuid.UUID) -> LessonRevision | None:
    return await db.get(LessonRevision, revision_id)


async def list_accepted_slides(
    db: AsyncSession, lesson_id: uuid.UUID
) -> Sequence[Row[Slide, str, bool]]:
    """Each slide, the storage key of its image, and whether learners may read the notes."""
    rows = await db.execute(
        select(Slide, MediaAsset.storage_key, SlideDeck.speaker_notes_visible)
        .join(SlideDeck, SlideDeck.id == Slide.deck_id)
        .join(MediaAsset, MediaAsset.id == Slide.image_media_asset_id)
        .where(SlideDeck.lesson_id == lesson_id, SlideDeck.status == SlideDeckStatus.ACCEPTED)
        .order_by(Slide.position)
    )
    return rows.all()
