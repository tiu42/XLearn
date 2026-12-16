"""Data access for the Lessons module (content.lesson_revisions)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import LessonRevision


async def find_revision(db: AsyncSession, revision_id: uuid.UUID) -> LessonRevision | None:
    return await db.get(LessonRevision, revision_id)
