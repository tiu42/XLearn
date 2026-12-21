"""Data access for the Lessons module (content.lesson_revisions, slide_decks, slides)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    ContentStatus,
    Course,
    Lesson,
    LessonRevision,
    MediaAsset,
    Module,
    Quiz,
    QuizSlot,
    Slide,
    SlideDeck,
    SlideDeckStatus,
)
from xlearn_core.common.managed_courses import managed_by


async def find_revision(db: AsyncSession, revision_id: uuid.UUID) -> LessonRevision | None:
    return await db.get(LessonRevision, revision_id)


async def list_accepted_slides(db: AsyncSession, lesson_id: uuid.UUID) -> Sequence[Row[Slide, str]]:
    """Each slide and the storage key of its image."""
    accepted = select(SlideDeck.id).where(
        SlideDeck.lesson_id == lesson_id, SlideDeck.status == SlideDeckStatus.ACCEPTED
    )
    return await _list_slides(db, await db.scalar(accepted))


async def list_preview_slides(db: AsyncSession, lesson_id: uuid.UUID) -> Sequence[Row[Slide, str]]:
    """The accepted deck, or the newest draft of a lesson without one."""
    deck = (
        select(SlideDeck.id)
        .where(SlideDeck.lesson_id == lesson_id, SlideDeck.status != SlideDeckStatus.SUPERSEDED)
        .order_by((SlideDeck.status == SlideDeckStatus.ACCEPTED).desc(), SlideDeck.version.desc())
        .limit(1)
    )
    return await _list_slides(db, await db.scalar(deck))


async def _list_slides(db: AsyncSession, deck_id: uuid.UUID | None) -> Sequence[Row[Slide, str]]:
    if deck_id is None:
        return []
    rows = await db.execute(
        select(Slide, MediaAsset.storage_key)
        .join(MediaAsset, MediaAsset.id == Slide.image_media_asset_id)
        .where(Slide.deck_id == deck_id)
        .order_by(Slide.position)
    )
    return rows.all()


async def find_managed_lesson(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID
) -> Lesson | None:
    """A lesson of a course the user manages, published or not; archived ones are gone."""
    lesson: Lesson | None = await db.scalar(
        select(Lesson)
        .join(Module, Module.id == Lesson.module_id)
        .join(Course, Course.id == Lesson.course_id)
        .where(
            Lesson.id == lesson_id,
            Lesson.status != ContentStatus.ARCHIVED,
            Module.status != ContentStatus.ARCHIVED,
            managed_by(user),
        )
    )
    return lesson


async def find_quiz(db: AsyncSession, lesson_id: uuid.UUID) -> tuple[Quiz, int, Decimal] | None:
    """The quiz of a lesson with its question count and total points."""
    quiz = await db.get(Quiz, lesson_id)
    if quiz is None:
        return None
    count, points = (
        await db.execute(
            select(func.count(), func.coalesce(func.sum(QuizSlot.points), 0)).where(
                QuizSlot.lesson_id == lesson_id
            )
        )
    ).one()
    return quiz, count, Decimal(points)
