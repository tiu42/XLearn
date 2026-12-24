"""Editing one lesson (UC-16 steps 2, 4 and 5). Adding, moving and deleting lessons is in the
Courses module (outline.py).

Everything about it has a draft: learners of a published course keep what they have until the
next publishing. Its title and settings are in the draft of the outline (24/12/2026). Only the
captions of a video they already have reach them at once.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import attachments, captions, draft_outline, lesson_images, storage
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    ContentStatus,
    CourseStatus,
    Lesson,
    LessonRevision,
    LessonType,
    MediaAsset,
    MediaKind,
    MediaStatus,
)
from xlearn_core.common.draft_outline import Outline
from xlearn_core.common.lesson_video import draft_video, published_video
from xlearn_core.common.managed_courses import content_changed, lock_for_editing, managed_lesson
from xlearn_core.common.media import CaptionsView, media_view
from xlearn_core.modules.lessons import checkpoint_authoring, repository, rich_text
from xlearn_core.modules.lessons.authoring_schemas import (
    AuthoringLesson,
    LessonAttachmentsInput,
    LessonImage,
    LessonPatch,
)
from xlearn_core.modules.quizzes import authoring as quiz_authoring
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError


def etag(updated_at: datetime) -> str:
    return f'"{updated_at.astimezone(UTC).isoformat()}"'


def _invalid(field: str, code: str) -> ProblemError:
    return ProblemError(
        400,
        "VALIDATION_FAILED",
        "Dữ liệu không hợp lệ",
        errors=[FieldError(field=field, code=code)],
    )


async def view_of(db: AsyncSession, lesson: Lesson) -> AuthoringLesson:
    published = (
        await repository.find_revision(db, lesson.published_revision_id)
        if lesson.published_revision_id
        else None
    )
    draft = (
        await repository.find_revision(db, lesson.draft_revision_id)
        if lesson.draft_revision_id
        else published
    )
    module_id, item = await draft_outline.place_of(db, lesson) or (
        lesson.module_id,
        draft_outline.of_lesson(lesson),
    )
    live = await published_video(db, lesson.id) if lesson.type == LessonType.VIDEO else None
    video = await draft_video(db, lesson) or live
    said = {
        media_id: CaptionsView(
            cue_count=info.cue_count, file_name=info.file_name, updated_at=info.updated_at
        )
        for media_id, info in (
            await captions.infos(db, {a.id for a in (video, live) if a is not None})
        ).items()
    }
    return AuthoringLesson(
        id=lesson.id,
        course_id=lesson.course_id,
        module_id=module_id,
        title=item.title,
        type=lesson.type,
        status=lesson.status,
        is_required=item.is_required,
        estimated_minutes=item.estimated_minutes,
        prerequisite_lesson_id=item.prerequisite_lesson_id,
        body=draft.body if draft else None,
        image_urls=await lesson_images.urls(db, draft.body) if draft else {},
        revision_no=draft.revision_no if draft else None,
        saved_at=draft.created_at if draft else None,
        published_revision_no=published.revision_no if published else None,
        published_at=published.published_at if published else None,
        allow_seek_forward=(
            lesson.allow_seek_forward
            if lesson.draft_allow_seek_forward is None
            else lesson.draft_allow_seek_forward
        ),
        video=media_view(video, said.get(video.id)) if video else None,
        published_video=media_view(live, said.get(live.id)) if live else None,
        checkpoints=(
            await checkpoint_authoring.view(db, lesson) if lesson.type == LessonType.VIDEO else []
        ),
        quiz=await quiz_authoring.view(db, lesson) if lesson.type == LessonType.QUIZ else None,
        attachments=await attachments.newest_of_lesson(db, lesson),
        updated_at=lesson.updated_at,
    )


async def get_lesson(db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID) -> AuthoringLesson:
    return await view_of(db, await managed_lesson(db, user, lesson_id))


async def update_lesson(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID, patch: LessonPatch, if_match: str
) -> AuthoringLesson:
    course_id = (await managed_lesson(db, user, lesson_id)).course_id
    course = await lock_for_editing(db, user, course_id)
    lesson = await managed_lesson(db, user, lesson_id)
    await db.refresh(lesson)  # as it is now that nobody else can change it
    if if_match.removeprefix("W/") != etag(lesson.updated_at):
        raise ProblemError(412, "PRECONDITION_FAILED", "Bài học vừa được sửa ở nơi khác")

    sent = patch.model_fields_set
    settings: dict[str, Any] = {
        name: getattr(patch, name)
        for name in ("title", "is_required", "estimated_minutes", "prerequisite_lesson_id")
        if name in sent
    }
    if settings:
        outline = await draft_outline.current(db, course)
        if "prerequisite_lesson_id" in settings:
            _check_prerequisite(outline, lesson.id, settings["prerequisite_lesson_id"])
        await draft_outline.save(
            db, user.user_id, course, _with_settings(outline, lesson.id, settings)
        )
    if patch.body is not None:
        await _save_body(db, user, lesson, patch.body)
    if patch.allow_seek_forward is not None:
        _require_video(lesson, "allowSeekForward")
        changed = patch.allow_seek_forward != lesson.allow_seek_forward
        lesson.draft_allow_seek_forward = patch.allow_seek_forward if changed else None
    if patch.checkpoints is not None:
        _require_video(lesson, "checkpoints")
        await checkpoint_authoring.save(db, lesson, patch.checkpoints)
    if patch.quiz is not None:
        await quiz_authoring.save(db, lesson, patch.quiz)

    now = await content_changed(db, course)
    lesson.updated_at = now
    await db.flush()
    view = await view_of(db, lesson)
    await db.commit()
    return view


async def set_attachments(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID, data: LessonAttachmentsInput
) -> AuthoringLesson:
    """The files of the lesson, saved by themselves: a draft when learners have the lesson.
    No If-Match and updated_at left alone, like the video."""
    course_id = (await managed_lesson(db, user, lesson_id)).course_id
    course = await lock_for_editing(db, user, course_id)
    lesson = await managed_lesson(db, user, lesson_id)
    await attachments.check(db, user.user_id, course_id, data.items)
    draft = None
    if course.status == CourseStatus.DRAFT or lesson.status != ContentStatus.PUBLISHED:
        await attachments.write(db, data.items, lesson_id=lesson.id)
    elif await attachments.differs(db, data.items, lesson_id=lesson.id):
        draft = attachments.dump(data.items)
    await db.execute(
        update(Lesson)
        .where(Lesson.id == lesson.id)
        .values(draft_attachments=draft, updated_at=Lesson.updated_at)
        .execution_options(synchronize_session=False)
    )
    await content_changed(db, course)
    await db.refresh(lesson)
    view = await view_of(db, lesson)
    await db.commit()
    return view


async def add_image(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID, data: bytes
) -> LessonImage:
    """An image for the text, stored at once; the body points at it once saved. Leaves the
    lesson and its ETag alone."""
    lesson = await managed_lesson(db, user, lesson_id)
    if lesson.type != LessonType.TEXT:
        raise _invalid("lessonId", "NOT_A_TEXT_LESSON")
    course_id = lesson.course_id
    await db.rollback()  # preparing an image is slow and must hold nothing
    try:
        image, width, height = await run_in_threadpool(lesson_images.prepare, data)
    except lesson_images.InvalidImageError as exc:
        raise ProblemError(422, "IMAGE_UNREADABLE", "Không đọc được ảnh này") from exc
    digest = hashlib.sha256(image).hexdigest()
    key = f"{lesson_images.PREFIX}{lesson_id}/{digest[:16]}.webp"
    await lock_for_editing(db, user, course_id)
    asset = await db.scalar(select(MediaAsset).where(MediaAsset.storage_key == key))
    if asset is None:
        await run_in_threadpool(storage.upload, key, image, lesson_images.MIME_TYPE)
        asset = MediaAsset(
            id=uuid7(),
            kind=MediaKind.IMAGE,
            storage_key=key,
            mime_type=lesson_images.MIME_TYPE,
            size_bytes=len(image),
            checksum_sha256=digest,
            status=MediaStatus.READY,
            uploaded_by=user.user_id,
        )
        db.add(asset)
        await db.flush()
    result = LessonImage(media_id=asset.id, url=storage.signed_url(key), width=width, height=height)
    await db.commit()
    return result


async def set_captions(
    db: AsyncSession,
    user: CurrentUser,
    lesson_id: uuid.UUID,
    data: bytes | None,
    file_name: str | None = None,
) -> AuthoringLesson:
    """Captions of the video the editor shows (the new one waiting for publishing, else the
    published one), or (None) none. They belong to the file, so those of the published video
    reach learners at once. No If-Match, and the lesson's ETag stays."""
    course_id = (await managed_lesson(db, user, lesson_id)).course_id
    await lock_for_editing(db, user, course_id)
    lesson = await managed_lesson(db, user, lesson_id)
    _require_video(lesson, "captions")
    video = await draft_video(db, lesson) or await published_video(db, lesson.id)
    if video is None:
        raise ProblemError(409, "NO_VIDEO", "Bài chưa có video để gắn phụ đề")
    if data is None:
        await captions.remove(db, video.id)
    else:
        try:
            cues = captions.parse(data)
        except captions.CaptionsError as exc:
            raise ProblemError(
                422, "CAPTIONS_UNREADABLE", "Không đọc được tệp phụ đề (WebVTT hoặc SRT, UTF-8)"
            ) from exc
        name = (file_name or "").strip()[:300] or None
        await captions.replace(db, video.id, cues, file_name=name, user_id=user.user_id)
    view = await view_of(db, lesson)
    await db.commit()
    return view


def _require_video(lesson: Lesson, field: str) -> None:
    if lesson.type != LessonType.VIDEO:
        raise _invalid(field, "NOT_A_VIDEO_LESSON")


async def set_video(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID, media_id: uuid.UUID | None
) -> AuthoringLesson:
    """Gives the lesson the video just uploaded, still being processed or not, as a draft; None
    drops the draft. Needs no If-Match and leaves updated_at alone: whoever has the lesson open
    can still save the rest of it."""
    course_id = (await managed_lesson(db, user, lesson_id)).course_id
    course = await lock_for_editing(db, user, course_id)
    lesson = await managed_lesson(db, user, lesson_id)
    await db.refresh(lesson)
    _require_video(lesson, "mediaId")
    if media_id is not None:
        asset = await db.get(MediaAsset, media_id)
        if (
            asset is None
            or asset.uploaded_by != user.user_id
            or asset.kind != MediaKind.VIDEO
            or asset.status == MediaStatus.UPLOADING
        ):
            raise ProblemError(404, "NOT_FOUND", "Không tìm thấy video")
        live = await published_video(db, lesson.id)
        if live is not None and live.id == media_id:
            media_id = None
    await db.execute(
        update(Lesson)
        .where(Lesson.id == lesson.id)
        .values(draft_video_id=media_id, updated_at=Lesson.updated_at)
        .execution_options(synchronize_session=False)
    )
    await content_changed(db, course)
    await db.refresh(lesson)
    view = await view_of(db, lesson)
    await db.commit()
    return view


def _check_prerequisite(
    outline: Outline, lesson_id: uuid.UUID, needed_id: uuid.UUID | None
) -> None:
    """A lesson that comes earlier in the same course, which also rules out circles. The one it
    already needs is not checked again."""
    lessons = draft_outline.lessons_of(outline)
    at = next(i for i, lesson in enumerate(lessons) if lesson.id == lesson_id)
    if needed_id is None or needed_id == lessons[at].prerequisite_lesson_id:
        return
    if needed_id not in {lesson.id for lesson in lessons[:at]}:
        raise _invalid("prerequisiteLessonId", "NOT_BEFORE")


def _with_settings(outline: Outline, lesson_id: uuid.UUID, settings: dict[str, Any]) -> Outline:
    return [
        module.model_copy(
            update={
                "lessons": [
                    lesson.model_copy(update=settings) if lesson.id == lesson_id else lesson
                    for lesson in module.lessons
                ]
            }
        )
        for module in outline
    ]


async def _save_body(
    db: AsyncSession, user: CurrentUser, lesson: Lesson, sent: rich_text.Node
) -> None:
    """A new revision, unless the text is the one already there."""
    if lesson.type != LessonType.TEXT:
        raise _invalid("body", "NOT_A_TEXT_LESSON")
    try:
        body = rich_text.clean(sent)
    except ValueError as exc:
        raise _invalid("body", "INVALID_BODY") from exc
    if await lesson_images.unknown(db, lesson_images.media_ids(body)):
        raise _invalid("body", "UNKNOWN_IMAGE")
    for revision_id in (lesson.published_revision_id, lesson.draft_revision_id):
        current = await repository.find_revision(db, revision_id) if revision_id else None
        if current is not None and current.body == body:
            lesson.draft_revision_id = current.id
            return
    last = await db.scalar(
        select(func.max(LessonRevision.revision_no)).where(LessonRevision.lesson_id == lesson.id)
    )
    revision = LessonRevision(
        id=uuid7(),
        lesson_id=lesson.id,
        revision_no=(last or 0) + 1,
        body=body,
        body_text=rich_text.plain_text(body),
        created_by=user.user_id,
    )
    db.add(revision)
    await db.flush()
    await db.refresh(revision)
    lesson.draft_revision_id = revision.id
