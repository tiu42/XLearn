"""A lesson as learners see it (UC-06 step 2)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import LessonType
from xlearn_core.common.db.models.learning import ProgressStatus
from xlearn_core.common.lesson_access import open_lesson
from xlearn_core.common.storage import signed_url
from xlearn_core.modules.lessons import repository
from xlearn_core.modules.lessons.schemas import (
    LessonLearnerView,
    SlideDeckLearnerView,
    SlideLearnerView,
)
from xlearn_shared.problem import ProblemError


async def get_lesson(
    db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID
) -> LessonLearnerView:
    """Reading it changes nothing; the client reports LESSON_OPEN."""
    opened = await open_lesson(db, user_id, lesson_id)
    lesson, progress = opened.lesson, opened.progress
    revision = (
        await repository.find_revision(db, lesson.published_revision_id)
        if lesson.published_revision_id
        else None
    )
    is_text, is_slides = lesson.type == LessonType.TEXT, lesson.type == LessonType.SLIDES
    return LessonLearnerView(
        id=lesson.id,
        course_id=lesson.course_id,
        title=lesson.title,
        type=lesson.type,
        body=revision.body if revision and (is_text or is_slides) else None,
        updated_at=revision.published_at if revision else None,
        progress_status=progress.status if progress else ProgressStatus.NOT_STARTED,
        resume_block_index=progress.position_ms if progress and is_text else None,
        resume_slide_no=progress.position_ms if progress and is_slides else None,
    )


async def get_lesson_slides(
    db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID
) -> SlideDeckLearnerView:
    opened = await open_lesson(db, user_id, lesson_id)
    # A video lesson may have a deck too, the source of its video: not for learners.
    if opened.lesson.type != LessonType.SLIDES:
        raise ProblemError(404, "NOT_FOUND", "Bài học này không có slide")
    return SlideDeckLearnerView(
        lesson_id=lesson_id,
        slides=[
            SlideLearnerView(
                position=slide.position,
                image_url=signed_url(image_key),
                title=slide.title,
                text_content=slide.text_content or "",
                speaker_notes=slide.speaker_notes if notes_visible else None,
            )
            for slide, image_key, notes_visible in await repository.list_accepted_slides(
                db, lesson_id
            )
        ],
    )
