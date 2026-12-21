"""The video a video lesson plays (UC-05). Shared by the Lessons and Learning modules."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import (
    Lesson,
    MediaAsset,
    MediaKind,
    MediaStatus,
    Resource,
    ResourceKind,
)
from xlearn_core.common.storage import signed_url


async def main_video(db: AsyncSession, lesson_id: uuid.UUID) -> MediaAsset | None:
    """None until a video has been uploaded and processed: learners have nothing to play."""
    asset = await published_video(db, lesson_id)
    return asset if asset is not None and is_playable(asset) else None


async def published_video(db: AsyncSession, lesson_id: uuid.UUID) -> MediaAsset | None:
    """What learners get once the lesson is published, playable or not."""
    asset: MediaAsset | None = await db.scalar(
        select(MediaAsset)
        .join(Resource, Resource.media_asset_id == MediaAsset.id)
        .where(
            Resource.lesson_id == lesson_id,
            Resource.kind == ResourceKind.MAIN_VIDEO,
            MediaAsset.kind == MediaKind.VIDEO,
        )
    )
    return asset


async def draft_video(db: AsyncSession, lesson: Lesson) -> MediaAsset | None:
    """The newer video waiting for the next publishing (UC-16 2a), playable or not."""
    if lesson.draft_video_id is None:
        return None
    return await db.get(MediaAsset, lesson.draft_video_id, populate_existing=True)


def is_playable(asset: MediaAsset) -> bool:
    return asset.status == MediaStatus.READY and (asset.duration_ms or 0) > 0


def playback_url(asset: MediaAsset) -> str:
    """What the Content Worker made of the upload; the file itself when there is none."""
    return signed_url(asset.playback_key or asset.storage_key)
