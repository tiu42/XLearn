"""Cover images of courses: what learners and instructors see, and preparing an upload."""

from __future__ import annotations

import io
import uuid
from collections.abc import Collection

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import storage
from xlearn_core.common.db.models.content import Course, MediaAsset, MediaStatus

WIDTH, HEIGHT = 1280, 720
MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 50_000_000  # a small file can unpack into a huge image
FORMATS = ("JPEG", "PNG", "WEBP")
MIME_TYPE = "image/webp"


class InvalidCoverError(Exception):
    """``code`` tells the client why: COVER_UNREADABLE or COVER_TOO_SMALL."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


async def cover_urls(db: AsyncSession, courses: Collection[Course]) -> dict[uuid.UUID, str]:
    """Signed URL per course; courses without a cover are left out."""
    wanted = {c.id: c.cover_image_id for c in courses if c.cover_image_id}
    if not wanted:
        return {}
    rows = await db.execute(
        select(MediaAsset.id, MediaAsset.storage_key).where(
            MediaAsset.id.in_(set(wanted.values())), MediaAsset.status == MediaStatus.READY
        )
    )
    urls = {asset_id: storage.signed_url(key) for asset_id, key in rows}
    return {course_id: urls[asset] for course_id, asset in wanted.items() if asset in urls}


def prepare(data: bytes) -> bytes:
    """Blocking. The image as 1280×720 WebP, cut around its center. Encoding it again also
    drops its metadata (GPS position, camera)."""
    try:
        with Image.open(io.BytesIO(data), formats=FORMATS) as source:
            if source.width * source.height > MAX_PIXELS:
                raise InvalidCoverError("COVER_UNREADABLE")
            upright = ImageOps.exif_transpose(source)
            if upright.width < WIDTH or upright.height < HEIGHT:
                raise InvalidCoverError("COVER_TOO_SMALL")
            rgba = upright.convert("RGBA")
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise InvalidCoverError("COVER_UNREADABLE") from exc
    fitted = ImageOps.fit(rgba, (WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (WIDTH, HEIGHT), "white")
    canvas.paste(fitted, mask=fitted.getchannel("A"))
    out = io.BytesIO()
    canvas.save(out, "WEBP", quality=82)
    return out.getvalue()
