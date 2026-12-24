"""Cover images of courses and exams: signing them for the browser, and keeping an upload."""

from __future__ import annotations

import hashlib
import io
import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import storage
from xlearn_core.common.db.models.content import (
    Course,
    MediaAsset,
    MediaKind,
    MediaStatus,
)
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import ProblemError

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
    return await signed_urls(db, {c.id: c.cover_image_id for c in courses})


async def signed_urls(
    db: AsyncSession, images: Mapping[uuid.UUID, uuid.UUID | None]
) -> dict[uuid.UUID, str]:
    """The same for anything with a cover: its id and its image's."""
    wanted = {id_: image for id_, image in images.items() if image}
    if not wanted:
        return {}
    rows = await db.execute(
        select(MediaAsset.id, MediaAsset.storage_key).where(
            MediaAsset.id.in_(set(wanted.values())), MediaAsset.status == MediaStatus.READY
        )
    )
    urls = {asset_id: storage.signed_url(key) for asset_id, key in rows}
    return {id_: urls[asset] for id_, asset in wanted.items() if asset in urls}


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


async def read_body(request: Request) -> bytes:
    """The raw image, given up as soon as it is over the limit."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise ProblemError(413, "COVER_TOO_LARGE", "Ảnh bìa tối đa 5 MB")
    return bytes(data)


@dataclass(frozen=True)
class StoredCover:
    key: str
    size: int
    digest: str


async def store(owner_id: uuid.UUID, data: bytes) -> StoredCover:
    """Prepares and uploads the image. Slow: call it outside a transaction."""
    try:
        image = await run_in_threadpool(prepare, data)
    except InvalidCoverError as exc:
        raise ProblemError(422, exc.code, "Không dùng được ảnh này làm ảnh bìa") from exc
    digest = hashlib.sha256(image).hexdigest()
    key = f"covers/{owner_id}/{digest[:16]}.webp"
    await run_in_threadpool(storage.upload, key, image, MIME_TYPE)
    return StoredCover(key=key, size=len(image), digest=digest)


async def asset_id(db: AsyncSession, cover: StoredCover, uploaded_by: uuid.UUID) -> uuid.UUID:
    """The media row of a stored cover, one per file."""
    asset = await db.scalar(select(MediaAsset).where(MediaAsset.storage_key == cover.key))
    if asset is None:
        asset = MediaAsset(
            id=uuid7(),
            kind=MediaKind.IMAGE,
            storage_key=cover.key,
            mime_type=MIME_TYPE,
            size_bytes=cover.size,
            checksum_sha256=cover.digest,
            status=MediaStatus.READY,
            uploaded_by=uploaded_by,
        )
        db.add(asset)
        await db.flush()
    return asset.id
