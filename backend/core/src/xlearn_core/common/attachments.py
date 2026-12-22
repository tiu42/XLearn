"""Files attached to a course or a lesson (UC-06 2a, UC-16 step 2, Figma 318:17999 "Tài liệu").

Rows of ``content.resources`` (kind ATTACHMENT) pointing at media uploaded with the purpose
ATTACHMENT, which are READY as soon as their upload completes. A list is saved whole and
reaches learners at once, like a course's information. Downloading never counts towards
completion. Shared by the Courses and Lessons modules.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from pathlib import PurePath

from sqlalchemy import ColumnElement, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import storage
from xlearn_core.common.db.models.content import (
    Lesson,
    MediaAsset,
    MediaKind,
    MediaStatus,
    Resource,
    ResourceKind,
)
from xlearn_core.common.schemas import ApiModel
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError

MAX_ATTACHMENTS = 30


class AttachmentView(ApiModel):
    id: uuid.UUID
    media_id: uuid.UUID
    title: str
    file_name: str | None
    mime_type: str
    size_bytes: int
    # A signed download link; None for whoever may not open the course's lessons.
    url: str | None


class AttachmentItem(ApiModel):
    media_id: uuid.UUID
    title: str | None = None


def _owner(course_id: uuid.UUID | None, lesson_id: uuid.UUID | None) -> ColumnElement[bool]:
    if course_id is not None:
        return Resource.course_id == course_id
    return Resource.lesson_id == lesson_id


async def list_views(
    db: AsyncSession,
    *,
    course_id: uuid.UUID | None = None,
    lesson_id: uuid.UUID | None = None,
    links: bool,
) -> list[AttachmentView]:
    rows = await db.execute(
        select(Resource, MediaAsset)
        .join(MediaAsset, MediaAsset.id == Resource.media_asset_id)
        .where(
            _owner(course_id, lesson_id),
            Resource.kind == ResourceKind.ATTACHMENT,
        )
        .order_by(Resource.position, Resource.created_at)
    )
    return [
        AttachmentView(
            id=resource.id,
            media_id=asset.id,
            title=resource.title or asset.original_filename or "Tài liệu",
            file_name=asset.original_filename,
            mime_type=asset.mime_type,
            size_bytes=asset.size_bytes,
            url=storage.signed_url(asset.storage_key, filename=_download_name(resource, asset))
            if links
            else None,
        )
        for resource, asset in rows
    ]


def _download_name(resource: Resource, asset: MediaAsset) -> str:
    """The title, with the file's extension when it lacks one."""
    extension = PurePath(asset.storage_key).suffix
    name = resource.title or asset.original_filename or "tai-lieu"
    return name if name.lower().endswith(extension.lower()) else name + extension


async def count_for_course(db: AsyncSession, course_id: uuid.UUID) -> int:
    return len(
        (
            await db.scalars(
                select(Resource.id).where(
                    Resource.course_id == course_id, Resource.kind == ResourceKind.ATTACHMENT
                )
            )
        ).all()
    )


def _invalid(code: str) -> ProblemError:
    return ProblemError(
        422, code, "Tệp đính kèm không dùng được", errors=[FieldError(field="items", code=code)]
    )


async def replace(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    *,
    lesson_id: uuid.UUID | None,
    items: Sequence[AttachmentItem],
) -> None:
    """The whole ordered list of the course (``lesson_id`` None) or of one of its lessons. A
    file must be READY, uploaded as an attachment, by the caller or already used in this
    course. Nothing is committed."""
    if len({i.media_id for i in items}) != len(items):
        raise _invalid("DUPLICATE_ATTACHMENT")
    wanted = {i.media_id for i in items}
    if wanted:
        assets = {
            a.id: a for a in await db.scalars(select(MediaAsset).where(MediaAsset.id.in_(wanted)))
        }
        lessons = select(Lesson.id).where(Lesson.course_id == course_id)
        used_here = set(
            await db.scalars(
                select(Resource.media_asset_id).where(
                    or_(Resource.course_id == course_id, Resource.lesson_id.in_(lessons))
                )
            )
        )
        for media_id in wanted:
            asset = assets.get(media_id)
            if (
                asset is None
                or asset.kind != MediaKind.ATTACHMENT
                or (asset.uploaded_by != user_id and media_id not in used_here)
            ):
                raise _invalid("UNKNOWN_ATTACHMENT")
            if asset.status != MediaStatus.READY:
                raise _invalid("ATTACHMENT_NOT_READY")
    target = _owner(None if lesson_id else course_id, lesson_id)
    await db.execute(delete(Resource).where(target, Resource.kind == ResourceKind.ATTACHMENT))
    db.add_all(
        Resource(
            id=uuid7(),
            course_id=course_id if lesson_id is None else None,
            lesson_id=lesson_id,
            kind=ResourceKind.ATTACHMENT,
            media_asset_id=item.media_id,
            title=(item.title or "").strip() or None,
            position=position,
        )
        for position, item in enumerate(items)
    )
    await db.flush()


async def copy(
    db: AsyncSession,
    *,
    from_course: uuid.UUID | None = None,
    to_course: uuid.UUID | None = None,
    lessons: dict[uuid.UUID, uuid.UUID] | None = None,
) -> None:
    """Duplicating a course (UC-15 1b): the copy lists the same files (shared, not copied)."""
    if from_course is not None and to_course is not None:
        for r in await db.scalars(
            select(Resource).where(
                Resource.course_id == from_course, Resource.kind == ResourceKind.ATTACHMENT
            )
        ):
            db.add(_clone(r, course_id=to_course, lesson_id=None))
    for old, new in (lessons or {}).items():
        for r in await db.scalars(
            select(Resource).where(
                Resource.lesson_id == old, Resource.kind == ResourceKind.ATTACHMENT
            )
        ):
            db.add(_clone(r, course_id=None, lesson_id=new))


def _clone(r: Resource, *, course_id: uuid.UUID | None, lesson_id: uuid.UUID | None) -> Resource:
    return Resource(
        id=uuid7(),
        course_id=course_id,
        lesson_id=lesson_id,
        kind=ResourceKind.ATTACHMENT,
        media_asset_id=r.media_asset_id,
        title=r.title,
        position=r.position,
    )
