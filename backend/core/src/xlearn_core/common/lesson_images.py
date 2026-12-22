"""Images in the text of a lesson (UC-16 step 2): preparing an upload and signing the images a
body points at. The body keeps a mediaId only, never an address: signed ones expire."""

from __future__ import annotations

import io
import uuid
from collections.abc import Iterator
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import storage
from xlearn_core.common.db.models.content import MediaAsset, MediaKind, MediaStatus

MAX_BYTES = 10 * 1024 * 1024
MAX_WIDTH = 1600
MAX_PIXELS = 50_000_000  # a small file can unpack into a huge image
FORMATS = ("JPEG", "PNG", "WEBP", "GIF")
MIME_TYPE = "image/webp"
PREFIX = "lesson-images/"


class InvalidImageError(Exception):
    pass


def prepare(data: bytes) -> tuple[bytes, int, int]:
    """Blocking. The image upright, at most MAX_WIDTH wide, as WebP without its metadata; with
    its width and height. A GIF gives its first frame."""
    try:
        with Image.open(io.BytesIO(data), formats=FORMATS) as source:
            if source.width * source.height > MAX_PIXELS:
                raise InvalidImageError("too many pixels")
            image = ImageOps.exif_transpose(source)
            image = image.convert("RGBA" if _has_alpha(image) else "RGB")
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise InvalidImageError("unreadable") from exc
    if image.width > MAX_WIDTH:
        height = max(1, round(image.height * MAX_WIDTH / image.width))
        image = image.resize((MAX_WIDTH, height), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, "WEBP", quality=85)
    return out.getvalue(), image.width, image.height


def _has_alpha(image: Image.Image) -> bool:
    return image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info


def media_ids(body: Any) -> set[uuid.UUID]:
    """The images a body points at; a malformed id is left out (the cleaner refuses it)."""
    found: set[uuid.UUID] = set()
    for node in _walk(body):
        if node.get("type") == "image":
            try:
                found.add(uuid.UUID(str((node.get("attrs") or {}).get("mediaId"))))
            except ValueError:
                continue
    return found


def _walk(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        yield node
        for child in node.get("content") or []:
            yield from _walk(child)


async def unknown(db: AsyncSession, ids: set[uuid.UUID]) -> bool:
    """Whether some id is not an image uploaded for a lesson."""
    if not ids:
        return False
    known = set(
        await db.scalars(
            select(MediaAsset.id).where(
                MediaAsset.id.in_(ids),
                MediaAsset.kind == MediaKind.IMAGE,
                MediaAsset.status == MediaStatus.READY,
                MediaAsset.storage_key.startswith(PREFIX),
            )
        )
    )
    return known != ids


async def urls(db: AsyncSession, body: Any) -> dict[str, str]:
    """A signed address per image of the body, by mediaId."""
    ids = media_ids(body)
    if not ids:
        return {}
    rows = await db.execute(
        select(MediaAsset.id, MediaAsset.storage_key).where(
            MediaAsset.id.in_(ids),
            MediaAsset.kind == MediaKind.IMAGE,
            MediaAsset.storage_key.startswith(PREFIX),
        )
    )
    return {str(media_id): storage.signed_url(key) for media_id, key in rows}
