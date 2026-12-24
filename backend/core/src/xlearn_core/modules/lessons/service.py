"""A lesson as learners see it (UC-05 step 2, UC-06 step 2), and previewed by who teaches it
(UC-15 step 5)."""

from __future__ import annotations

import uuid

from sqlalchemy import Row
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import attachments, captions, draft_outline, draft_quiz, lesson_images
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import LessonType, Slide
from xlearn_core.common.db.models.learning import ProgressStatus
from xlearn_core.common.lesson_access import open_lesson
from xlearn_core.common.lesson_video import draft_video, is_playable, main_video, playback_url
from xlearn_core.common.managed_courses import managed_lesson
from xlearn_core.common.storage import signed_url
from xlearn_core.common.video_checkpoints import markers
from xlearn_core.modules.lessons import checkpoint_authoring, repository
from xlearn_core.modules.lessons.schemas import (
    CaptionCue,
    LessonLearnerView,
    LessonPreview,
    QuizPreview,
    SlideDeckLearnerView,
    SlideLearnerView,
    VideoFormat,
    VideoLearnerView,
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
    video = await main_video(db, lesson.id) if lesson.type == LessonType.VIDEO else None
    return LessonLearnerView(
        id=lesson.id,
        course_id=lesson.course_id,
        title=lesson.title,
        type=lesson.type,
        # The text of a text lesson; what the slides, the video or the quiz are about.
        body=revision.body if revision else None,
        image_urls=await lesson_images.urls(db, revision.body) if revision else {},
        updated_at=revision.published_at if revision else None,
        progress_status=progress.status if progress else ProgressStatus.NOT_STARTED,
        resume_block_index=progress.position_ms if progress and is_text else None,
        resume_slide_no=progress.position_ms if progress and is_slides else None,
        resume_position_ms=progress.position_ms if progress and video else None,
        video=VideoLearnerView(
            url=playback_url(video),
            format=VideoFormat.MP4,
            duration_ms=video.duration_ms or 0,
            max_position_ms=progress.max_position_ms if progress else 0,
            allow_seek_forward=lesson.allow_seek_forward,
            checkpoints=await markers(db, user_id, lesson.id),
            captions=await _captions(db, video.id),
        )
        if video
        else None,
        attachments=await attachments.list_views(db, lesson_id=lesson.id, links=True),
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
        slides=[_slide(row) for row in await repository.list_accepted_slides(db, lesson_id)],
    )


def _slide(row: Row[Slide, str]) -> SlideLearnerView:
    slide, image_key = row
    return SlideLearnerView(
        position=slide.position,
        image_url=signed_url(image_key),
        title=slide.title,
        text_content=slide.text_content or "",
    )


async def preview_lesson(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID
) -> LessonPreview:
    """UC-15 step 5: any lesson of a course the user may preview (a training manager: any
    course), its draft when it has one. Nothing is written, no order of lessons is kept and the
    video can be moved freely."""
    lesson = await managed_lesson(db, user, lesson_id, visible=True)
    place = await draft_outline.place_of(db, lesson)
    revision_id = lesson.draft_revision_id or lesson.published_revision_id
    revision = await repository.find_revision(db, revision_id) if revision_id else None
    video = None
    if lesson.type == LessonType.VIDEO:
        video = await draft_video(db, lesson)
        if video is None or not is_playable(video):  # still being processed, say
            video = await main_video(db, lesson.id)
    marks, questions = (
        await checkpoint_authoring.preview(db, lesson, video.duration_ms or 0)
        if video
        else ([], [])
    )
    slides = (
        await repository.list_preview_slides(db, lesson.id)
        if lesson.type == LessonType.SLIDES
        else []
    )
    quiz = await draft_quiz.current(db, lesson) if lesson.type == LessonType.QUIZ else None
    return LessonPreview(
        lesson=LessonLearnerView(
            id=lesson.id,
            course_id=lesson.course_id,
            title=place[1].title if place else lesson.title,
            type=lesson.type,
            body=revision.body if revision else None,
            image_urls=await lesson_images.urls(db, revision.body) if revision else {},
            updated_at=(revision.published_at or revision.created_at) if revision else None,
            progress_status=ProgressStatus.NOT_STARTED,
            resume_block_index=None,
            resume_slide_no=None,
            resume_position_ms=None,
            video=VideoLearnerView(
                url=playback_url(video),
                format=VideoFormat.MP4,
                duration_ms=video.duration_ms or 0,
                max_position_ms=0,
                allow_seek_forward=True,
                checkpoints=marks,
                captions=await _captions(db, video.id),
            )
            if video
            else None,
            attachments=await attachments.newest_of_lesson(db, lesson),
        ),
        slides=[_slide(row) for row in slides],
        quiz=QuizPreview(
            question_count=len(quiz.slots),
            total_points=float(quiz.total_points),
            pass_score=float(quiz.settings.pass_score),
            time_limit_minutes=quiz.settings.time_limit_minutes,
            max_attempts=quiz.settings.max_attempts,
            grading_method=quiz.settings.grading_method,
            opens_at=quiz.settings.opens_at,
            closes_at=quiz.settings.closes_at,
        )
        if quiz
        else None,
        checkpoint_questions=questions,
    )


async def _captions(db: AsyncSession, media_id: uuid.UUID) -> list[CaptionCue]:
    return [
        CaptionCue(start_ms=cue.start_ms, end_ms=cue.end_ms, text=cue.text)
        for cue in await captions.cues_of(db, media_id)
    ]
