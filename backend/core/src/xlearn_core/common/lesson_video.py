"""The video a video lesson plays (UC-05). Shared by the Lessons and Learning modules."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import (
    MediaAsset,
    MediaKind,
    MediaStatus,
    Resource,
    ResourceKind,
)


async def main_video(db: AsyncSession, lesson_id: uuid.UUID) -> MediaAsset | None:
    """None until a video has been uploaded and processed: learners have nothing to play."""
    asset: MediaAsset | None = await db.scalar(
        select(MediaAsset)
        .join(Resource, Resource.media_asset_id == MediaAsset.id)
        .where(
            Resource.lesson_id == lesson_id,
            Resource.kind == ResourceKind.MAIN_VIDEO,
            MediaAsset.kind == MediaKind.VIDEO,
            MediaAsset.status == MediaStatus.READY,
            MediaAsset.duration_ms > 0,
        )
    )
    return asset
