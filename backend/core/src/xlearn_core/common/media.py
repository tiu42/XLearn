"""An uploaded file as its instructor sees it (UC-16 2a). Shared by the Media module (uploading,
following the processing) and the Lessons module (the video of a lesson)."""

from __future__ import annotations

import uuid
from datetime import datetime

from xlearn_core.common.db.models.content import MediaAsset, MediaKind, MediaStatus
from xlearn_core.common.lesson_video import is_playable, playback_url
from xlearn_core.common.schemas import ApiModel


class CaptionsView(ApiModel):
    cue_count: int
    file_name: str | None
    updated_at: datetime


class MediaAssetView(ApiModel):
    id: uuid.UUID
    kind: MediaKind
    status: MediaStatus
    original_filename: str | None
    size_bytes: int
    duration_ms: int | None
    processing_pct: int
    failure_code: str | None
    url: str | None
    created_at: datetime
    # A video's captions as the editor shows them; only in the authoring view of a lesson.
    captions: CaptionsView | None = None


def media_view(asset: MediaAsset, captions: CaptionsView | None = None) -> MediaAssetView:
    return MediaAssetView(
        id=asset.id,
        kind=asset.kind,
        status=asset.status,
        original_filename=asset.original_filename,
        size_bytes=asset.size_bytes,
        duration_ms=asset.duration_ms,
        processing_pct=asset.processing_pct,
        failure_code=asset.failure_code,
        url=playback_url(asset) if is_playable(asset) else None,
        created_at=asset.created_at,
        captions=captions,
    )
