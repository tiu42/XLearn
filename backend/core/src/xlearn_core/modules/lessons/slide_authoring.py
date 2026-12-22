"""The slides of a lesson for its instructor (UC-16 2d): the file given to it, its pages with
their speaker notes. The pages themselves cannot be edited: a corrected file replaces the old."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    Course,
    Lesson,
    LessonType,
    MediaAsset,
    MediaKind,
    MediaStatus,
    Slide,
    SlideDeck,
    SlideDeckStatus,
)
from xlearn_core.common.managed_courses import content_changed, lock_for_editing, managed_lesson
from xlearn_core.common.media import media_view
from xlearn_core.common.slide_decks import accepted_deck, current_deck, uploaded_draft
from xlearn_core.common.storage import signed_url
from xlearn_core.modules.lessons import repository
from xlearn_core.modules.lessons.authoring_schemas import (
    AuthoringSlide,
    AuthoringSlideDeck,
    LessonSlides,
    PublishedSlideDeck,
)
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError


def _require_slides(lesson: Lesson) -> None:
    if lesson.type != LessonType.SLIDES:
        raise ProblemError(
            400,
            "VALIDATION_FAILED",
            "Bài học này không phải bài slide",
            errors=[FieldError(field="lessonId", code="NOT_A_SLIDE_LESSON")],
        )


async def view(db: AsyncSession, lesson: Lesson) -> LessonSlides:
    deck = await current_deck(db, lesson.id)
    live = await accepted_deck(db, lesson.id)
    return LessonSlides(
        deck=await _deck(db, deck) if deck else None,
        published=await _published(db, live) if live else None,
    )


async def _source(db: AsyncSession, deck: SlideDeck) -> MediaAsset | None:
    if deck.source_media_asset_id is None:
        return None
    return await db.get(MediaAsset, deck.source_media_asset_id, populate_existing=True)


async def _deck(db: AsyncSession, deck: SlideDeck) -> AuthoringSlideDeck:
    source = await _source(db, deck)
    return AuthoringSlideDeck(
        id=deck.id,
        version=deck.version,
        status=deck.status,
        source=media_view(source) if source else None,
        slides=[
            AuthoringSlide(
                position=slide.position,
                image_url=signed_url(image_key),
                text_content=slide.text_content or "",
                speaker_notes=slide.speaker_notes,
            )
            for slide, image_key in await repository.list_slides(db, deck.id)
        ],
    )


async def _published(db: AsyncSession, deck: SlideDeck) -> PublishedSlideDeck:
    source = await _source(db, deck)
    count = await db.scalar(select(func.count()).select_from(Slide).where(Slide.deck_id == deck.id))
    return PublishedSlideDeck(
        id=deck.id,
        version=deck.version,
        original_filename=source.original_filename if source else None,
        slide_count=count or 0,
    )


async def get_slides(db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID) -> LessonSlides:
    lesson = await managed_lesson(db, user, lesson_id)
    _require_slides(lesson)
    return await view(db, lesson)


async def _locked(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID
) -> tuple[Course, Lesson, SlideDeck | None]:
    """And the draft there is, if any."""
    course_id = (await managed_lesson(db, user, lesson_id)).course_id
    course = await lock_for_editing(db, user, course_id)
    lesson = await managed_lesson(db, user, lesson_id)
    _require_slides(lesson)
    draft = await db.scalar(
        select(SlideDeck).where(SlideDeck.lesson_id == lesson.id, uploaded_draft)
    )
    return course, lesson, draft


async def set_slides(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID, media_id: uuid.UUID
) -> LessonSlides:
    """Gives the lesson the file just uploaded, as a new version waiting for publishing. The
    Content Worker starts on a file once it belongs to a deck. Like the video, it needs no
    If-Match and leaves the ETag of the lesson alone."""
    course, lesson, draft = await _locked(db, user, lesson_id)
    if draft is None or draft.source_media_asset_id != media_id:
        asset = await db.get(MediaAsset, media_id)
        if (
            asset is None
            or asset.uploaded_by != user.user_id
            or asset.kind != MediaKind.DOCUMENT
            or asset.status == MediaStatus.UPLOADING
        ):
            raise ProblemError(404, "NOT_FOUND", "Không tìm thấy tệp")
        if await db.scalar(
            select(SlideDeck.id).where(SlideDeck.source_media_asset_id == media_id).limit(1)
        ):
            raise ProblemError(409, "MEDIA_IN_USE", "Tệp này đã dùng cho một bộ slide")
        if draft is not None:
            draft.status = SlideDeckStatus.SUPERSEDED
        last = await db.scalar(
            select(func.max(SlideDeck.version)).where(SlideDeck.lesson_id == lesson.id)
        )
        db.add(
            SlideDeck(
                id=uuid7(),
                lesson_id=lesson.id,
                version=(last or 0) + 1,
                status=SlideDeckStatus.DRAFT,
                source_media_asset_id=media_id,
                created_by=user.user_id,
            )
        )
        await content_changed(db, course)
    shown = await view(db, lesson)
    await db.commit()
    return shown


async def drop_draft(db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID) -> LessonSlides:
    """Back to what learners have."""
    course, lesson, draft = await _locked(db, user, lesson_id)
    if draft is not None:
        draft.status = SlideDeckStatus.SUPERSEDED
        await content_changed(db, course)
    shown = await view(db, lesson)
    await db.commit()
    return shown
