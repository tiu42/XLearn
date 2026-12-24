"""Files attached to a course or a lesson (UC-06 2a, UC-16 step 2, Figma 318:17999 "Tài liệu").

Rows of ``content.resources`` (kind ATTACHMENT) pointing at media uploaded with the purpose
ATTACHMENT, which are READY as soon as their upload completes. A list is saved whole. Of a
published course it waits for the next publishing (24/12/2026): ``courses.draft_info`` and
``lessons.draft_attachments`` hold it until then. Downloading never counts towards completion.
Shared by the Courses and Lessons modules.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from pathlib import PurePath
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import ColumnElement, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import storage
from xlearn_core.common.db.models.content import (
    Course,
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


_ITEMS = TypeAdapter(list[AttachmentItem])


def load(items: Any) -> list[AttachmentItem]:
    return _ITEMS.validate_python(items)


def dump(items: Sequence[AttachmentItem]) -> list[dict[str, Any]]:
    """For a draft."""
    return [
        {"media_id": str(item.media_id), "title": (item.title or "").strip() or None}
        for item in items
    ]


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
    return [_view(resource.id, resource.title, asset, links=links) for resource, asset in rows]


async def draft_views(db: AsyncSession, items: Sequence[AttachmentItem]) -> list[AttachmentView]:
    """A list still in a draft, for who teaches the course. The files have no row of their own
    yet: they go by the id of the media."""
    ids = [item.media_id for item in items]
    assets = {
        asset.id: asset
        for asset in await db.scalars(select(MediaAsset).where(MediaAsset.id.in_(ids)))
    }
    return [
        _view(item.media_id, item.title, assets[item.media_id], links=True)
        for item in items
        if item.media_id in assets
    ]


async def newest_of_lesson(db: AsyncSession, lesson: Lesson) -> list[AttachmentView]:
    """For who teaches the course: the draft, else what learners have."""
    if lesson.draft_attachments is not None:
        return await draft_views(db, load(lesson.draft_attachments))
    return await list_views(db, lesson_id=lesson.id, links=True)


def _view(id_: uuid.UUID, title: str | None, asset: MediaAsset, *, links: bool) -> AttachmentView:
    return AttachmentView(
        id=id_,
        media_id=asset.id,
        title=title or asset.original_filename or "Tài liệu",
        file_name=asset.original_filename,
        mime_type=asset.mime_type,
        size_bytes=asset.size_bytes,
        url=storage.signed_url(asset.storage_key, filename=_download_name(title, asset))
        if links
        else None,
    )


def _download_name(title: str | None, asset: MediaAsset) -> str:
    """The title, with the file's extension when it lacks one."""
    extension = PurePath(asset.storage_key).suffix
    name = title or asset.original_filename or "tai-lieu"
    return name if name.lower().endswith(extension.lower()) else name + extension


def _invalid(code: str) -> ProblemError:
    return ProblemError(
        422, code, "Tệp đính kèm không dùng được", errors=[FieldError(field="items", code=code)]
    )


async def check(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    items: Sequence[AttachmentItem],
) -> None:
    """A list for the course or one of its lessons. A file must be READY, uploaded as an
    attachment, by the caller or already used in this course, a draft included."""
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
        ) | await _in_drafts(db, course_id)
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


async def _in_drafts(db: AsyncSession, course_id: uuid.UUID) -> set[uuid.UUID]:
    of_course = await db.scalar(
        select(Course.draft_info["attachments"]).where(Course.id == course_id)
    )
    of_lessons = await db.scalars(
        select(Lesson.draft_attachments).where(
            Lesson.course_id == course_id, Lesson.draft_attachments.is_not(None)
        )
    )
    return {item.media_id for items in (of_course, *of_lessons) for item in load(items or [])}


async def differs(
    db: AsyncSession,
    items: Sequence[AttachmentItem],
    *,
    course_id: uuid.UUID | None = None,
    lesson_id: uuid.UUID | None = None,
) -> bool:
    """From what learners have."""
    rows = await db.execute(
        select(Resource.media_asset_id, Resource.title)
        .where(_owner(course_id, lesson_id), Resource.kind == ResourceKind.ATTACHMENT)
        .order_by(Resource.position, Resource.created_at)
    )
    live = [AttachmentItem(media_id=media_id, title=title) for media_id, title in rows]
    return dump(items) != dump(live)


async def write(
    db: AsyncSession,
    items: Sequence[AttachmentItem],
    *,
    course_id: uuid.UUID | None = None,
    lesson_id: uuid.UUID | None = None,
) -> None:
    """The whole ordered list learners have from now on. Nothing is committed."""
    target = _owner(course_id, lesson_id)
    await db.execute(delete(Resource).where(target, Resource.kind == ResourceKind.ATTACHMENT))
    db.add_all(
        Resource(
            id=uuid7(),
            course_id=course_id,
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
