"""Uploading a video (UC-16 2a) or the file of a slide lesson (2d). The browser sends
it in parts straight to object storage; the Content Worker (xlearn_ai.workers.media_pipeline)
then takes every asset left PROCESSING."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from pathlib import PurePath

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import storage
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    Course,
    Lesson,
    MediaAsset,
    MediaKind,
    MediaStatus,
    Resource,
    SlideDeck,
)
from xlearn_core.common.managed_courses import managed_by
from xlearn_core.common.media import MediaAssetView, media_view
from xlearn_core.modules.media.schemas import (
    MediaPart,
    MediaParts,
    MediaPartsInput,
    MediaPurpose,
    MediaUpload,
    MediaUploadInput,
)
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import ProblemError

MAX_VIDEO_BYTES = 4 * 1024**3
MAX_DOCUMENT_BYTES = 50 * 1024**2
PART_BYTES = 16 * 1024**2
MAX_ATTACHMENT_BYTES = 100 * 1024**2
# Images come another way (covers) or from the Content Worker (slides).
UPLOADED = (MediaKind.VIDEO, MediaKind.DOCUMENT, MediaKind.ATTACHMENT)


@dataclass(frozen=True)
class FileType:
    kind: MediaKind
    mime_type: str


# By extension: browsers do not agree on the MIME type of .mkv and .mov.
FILE_TYPES = {
    ".mp4": FileType(MediaKind.VIDEO, "video/mp4"),
    ".m4v": FileType(MediaKind.VIDEO, "video/mp4"),
    ".mov": FileType(MediaKind.VIDEO, "video/quicktime"),
    ".webm": FileType(MediaKind.VIDEO, "video/webm"),
    ".mkv": FileType(MediaKind.VIDEO, "video/x-matroska"),
    # PPTX waits until the Content Worker ships with LibreOffice; until then instructors export
    # their deck as PDF. The worker still converts PPTX, so adding it back is one line here.
    ".pdf": FileType(MediaKind.DOCUMENT, "application/pdf"),
}


# Attachments (UC-06 2a): documents, sheets, slides, text, archives and images.
ATTACHMENT_TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".zip": "application/zip",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def _not_found() -> ProblemError:
    return ProblemError(404, "NOT_FOUND", "Không tìm thấy tệp")


def _part_count(size_bytes: int) -> int:
    return -(-size_bytes // PART_BYTES)


async def create_upload(db: AsyncSession, user: CurrentUser, data: MediaUploadInput) -> MediaUpload:
    extension = PurePath(data.filename).suffix.lower()
    if data.purpose == MediaPurpose.ATTACHMENT:
        return await _create_attachment_upload(db, user, data, extension)
    file_type = FILE_TYPES.get(extension)
    if file_type is None:
        raise ProblemError(415, "UNSUPPORTED_MEDIA_TYPE", "Định dạng tệp không được hỗ trợ")
    is_video = file_type.kind == MediaKind.VIDEO
    if data.size_bytes > (MAX_VIDEO_BYTES if is_video else MAX_DOCUMENT_BYTES):
        limit = "Video quá 4 GB" if is_video else "Tệp trình chiếu quá 50 MB"
        raise ProblemError(413, "FILE_TOO_LARGE", limit)
    media_id = uuid7()
    key = f"{'videos' if is_video else 'slides'}/{media_id}/original{extension}"
    upload_id = await asyncio.to_thread(storage.start_upload, key, file_type.mime_type)
    db.add(
        MediaAsset(
            id=media_id,
            kind=file_type.kind,
            storage_key=key,
            original_filename=data.filename,
            mime_type=file_type.mime_type,
            size_bytes=data.size_bytes,
            status=MediaStatus.UPLOADING,
            upload_id=upload_id,
            uploaded_by=user.user_id,
        )
    )
    await db.commit()
    return MediaUpload(
        media_id=media_id,
        part_size_bytes=PART_BYTES,
        part_count=_part_count(data.size_bytes),
    )


async def _create_attachment_upload(
    db: AsyncSession, user: CurrentUser, data: MediaUploadInput, extension: str
) -> MediaUpload:
    mime_type = ATTACHMENT_TYPES.get(extension)
    if mime_type is None:
        raise ProblemError(415, "UNSUPPORTED_MEDIA_TYPE", "Định dạng tệp không được hỗ trợ")
    if data.size_bytes > MAX_ATTACHMENT_BYTES:
        raise ProblemError(413, "FILE_TOO_LARGE", "Tệp đính kèm quá 100 MB")
    media_id = uuid7()
    key = f"attachments/{media_id}/original{extension}"
    upload_id = await asyncio.to_thread(storage.start_upload, key, mime_type)
    db.add(
        MediaAsset(
            id=media_id,
            kind=MediaKind.ATTACHMENT,
            storage_key=key,
            original_filename=data.filename,
            mime_type=mime_type,
            size_bytes=data.size_bytes,
            status=MediaStatus.UPLOADING,
            upload_id=upload_id,
            uploaded_by=user.user_id,
        )
    )
    await db.commit()
    return MediaUpload(
        media_id=media_id, part_size_bytes=PART_BYTES, part_count=_part_count(data.size_bytes)
    )


async def _own(
    db: AsyncSession, user: CurrentUser, media_id: uuid.UUID, *, lock: bool = False
) -> MediaAsset:
    """Only who started an upload goes on with it."""
    query = select(MediaAsset).where(
        MediaAsset.id == media_id,
        MediaAsset.uploaded_by == user.user_id,
        MediaAsset.kind.in_(UPLOADED),
    )
    asset: MediaAsset | None = await db.scalar(query.with_for_update() if lock else query)
    if asset is None:
        raise _not_found()
    return asset


async def sign_parts(
    db: AsyncSession, user: CurrentUser, media_id: uuid.UUID, data: MediaPartsInput
) -> MediaParts:
    asset = await _own(db, user, media_id)
    if asset.status != MediaStatus.UPLOADING or asset.upload_id is None:
        raise ProblemError(409, "UPLOAD_CLOSED", "Lần tải lên này đã kết thúc")
    if max(data.part_numbers) > _part_count(asset.size_bytes):
        raise ProblemError(400, "VALIDATION_FAILED", "Tệp không có phần này")
    return MediaParts(
        parts=[
            MediaPart(part_number=n, url=storage.part_url(asset.storage_key, asset.upload_id, n))
            for n in data.part_numbers
        ]
    )


async def complete_upload(
    db: AsyncSession, user: CurrentUser, media_id: uuid.UUID
) -> MediaAssetView:
    """All parts are there: from now on the Content Worker has it. Repeating it is fine."""
    asset = await _own(db, user, media_id, lock=True)
    if asset.status == MediaStatus.UPLOADING and asset.upload_id is not None:
        if not await asyncio.to_thread(
            storage.finish_upload, asset.storage_key, asset.upload_id, asset.size_bytes
        ):
            raise ProblemError(409, "UPLOAD_INCOMPLETE", "Tệp chưa được tải lên đủ")
        # An attachment is ready at once; a video or a slide file waits for the Content Worker.
        asset.status = (
            MediaStatus.READY if asset.kind == MediaKind.ATTACHMENT else MediaStatus.PROCESSING
        )
        asset.upload_id = None
        await db.flush()
        await db.refresh(asset)
    view = media_view(asset)
    await db.commit()
    return view


async def cancel_upload(db: AsyncSession, user: CurrentUser, media_id: uuid.UUID) -> None:
    asset = await _own(db, user, media_id, lock=True)
    if asset.status != MediaStatus.UPLOADING or asset.upload_id is None:
        return  # over already, one way or the other
    await asyncio.to_thread(storage.abort_upload, asset.storage_key, asset.upload_id)
    asset.status = MediaStatus.FAILED
    asset.failure_code = "UPLOAD_CANCELED"
    asset.upload_id = None
    await db.commit()


async def get_media(db: AsyncSession, user: CurrentUser, media_id: uuid.UUID) -> MediaAssetView:
    """For who uploaded it, and who manages a course that uses it."""
    in_lesson = or_(
        Lesson.draft_video_id == media_id,
        Lesson.id.in_(select(Resource.lesson_id).where(Resource.media_asset_id == media_id)),
        Lesson.id.in_(
            select(SlideDeck.lesson_id).where(SlideDeck.source_media_asset_id == media_id)
        ),
    )
    used = exists(
        select(Lesson.id)
        .join(Course, Course.id == Lesson.course_id)
        .where(managed_by(user), in_lesson)
    )
    asset: MediaAsset | None = await db.scalar(
        select(MediaAsset).where(
            MediaAsset.id == media_id,
            MediaAsset.kind.in_(UPLOADED),
            or_(MediaAsset.uploaded_by == user.user_id, used),
        )
    )
    if asset is None:
        raise _not_found()
    return media_view(asset)
