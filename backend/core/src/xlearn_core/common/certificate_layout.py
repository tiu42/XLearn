"""The company-wide certificate layout (UC-22 step 6): what the certificate page and the PDF
print besides the certificate itself. Each save is a new version; a certificate keeps the one
active when it was issued, and one issued before any existed shows the active one."""

from __future__ import annotations

import io
import uuid
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import storage
from xlearn_core.common.db.models.content import MediaAsset
from xlearn_core.common.db.models.learning import CertificateSettings

MAX_BYTES = 2 * 1024 * 1024
MAX_PIXELS = 25_000_000
BOX = (1200, 600)
FORMATS = ("JPEG", "PNG", "WEBP")
MIME_TYPE = "image/png"


class InvalidImageError(Exception):
    pass


@dataclass(frozen=True)
class Layout:
    settings_id: uuid.UUID | None = None
    company_name: str | None = None
    signer_name: str | None = None
    signer_title: str | None = None
    logo_key: str | None = None
    signature_key: str | None = None


async def active(db: AsyncSession) -> CertificateSettings | None:
    return await db.scalar(select(CertificateSettings).where(CertificateSettings.is_active))


async def _keys(db: AsyncSession, ids: list[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    wanted = [i for i in ids if i]
    if not wanted:
        return {}
    rows = await db.execute(
        select(MediaAsset.id, MediaAsset.storage_key).where(MediaAsset.id.in_(wanted))
    )
    return {i: k for i, k in rows}


async def layout_of(db: AsyncSession, settings: CertificateSettings | None) -> Layout:
    if settings is None:
        return Layout()
    keys = await _keys(db, [settings.logo_image_id, settings.signature_image_id])
    return Layout(
        settings_id=settings.id,
        company_name=settings.company_name,
        signer_name=settings.signer_name,
        signer_title=settings.signer_title,
        logo_key=keys.get(settings.logo_image_id) if settings.logo_image_id else None,
        signature_key=(
            keys.get(settings.signature_image_id) if settings.signature_image_id else None
        ),
    )


async def for_certificate(db: AsyncSession, settings_id: uuid.UUID | None) -> Layout:
    """The version the certificate was issued with, else (issued before any) the active one."""
    settings = await db.get(CertificateSettings, settings_id) if settings_id else None
    return await layout_of(db, settings or await active(db))


def url(key: str | None) -> str | None:
    return storage.signed_url(key) if key else None


def prepare(data: bytes) -> bytes:
    """Blocking. A logo or a signature as PNG within 1200×600, transparency kept, metadata
    dropped."""
    try:
        with Image.open(io.BytesIO(data), formats=FORMATS) as source:
            if source.width * source.height > MAX_PIXELS:
                raise InvalidImageError
            image = ImageOps.exif_transpose(source).convert("RGBA")
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise InvalidImageError from exc
    image.thumbnail(BOX, Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()
