"""SCR-A10 Mẫu chứng chỉ (UC-22 step 6, Figma 355:20758): the Admin sets the company name,
logo and signer printed on every certificate issued from then on."""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from xlearn_core.common import audit, certificate_layout, storage
from xlearn_core.common.db.models.content import MediaAsset, MediaKind, MediaStatus
from xlearn_core.common.db.models.learning import CertificateSettings
from xlearn_core.modules.learning.schemas import (
    CertificateImage,
    CertificateSettingsInput,
    CertificateSettingsOut,
)
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError

IMAGE_PREFIX = "certificate-images/"


def _image(asset_id: uuid.UUID | None, key: str | None) -> CertificateImage | None:
    if asset_id is None or key is None:
        return None
    return CertificateImage(id=asset_id, url=storage.signed_url(key))


async def current(db: AsyncSession) -> CertificateSettingsOut:
    settings = await certificate_layout.active(db)
    layout = await certificate_layout.layout_of(db, settings)
    return CertificateSettingsOut(
        id=settings.id if settings else None,
        company_name=layout.company_name,
        signer_name=layout.signer_name,
        signer_title=layout.signer_title,
        logo=_image(settings.logo_image_id if settings else None, layout.logo_key),
        signature=_image(settings.signature_image_id if settings else None, layout.signature_key),
        updated_at=settings.created_at if settings else None,
    )


async def _check_image(db: AsyncSession, asset_id: uuid.UUID | None, field: str) -> None:
    if asset_id is None:
        return
    key = await db.scalar(select(MediaAsset.storage_key).where(MediaAsset.id == asset_id))
    if key is None or not key.startswith(IMAGE_PREFIX):
        raise ProblemError(
            422,
            "UNKNOWN_IMAGE",
            "Ảnh không tồn tại",
            errors=[FieldError(field=field, code="UNKNOWN_IMAGE")],
        )


async def save(
    db: AsyncSession, actor_id: uuid.UUID, body: CertificateSettingsInput
) -> CertificateSettingsOut:
    """A new version; certificates already issued keep theirs."""
    await _check_image(db, body.logo_image_id, "logoImageId")
    await _check_image(db, body.signature_image_id, "signatureImageId")
    before = await certificate_layout.active(db)
    await db.execute(
        update(CertificateSettings).where(CertificateSettings.is_active).values(is_active=False)
    )
    await db.flush()
    settings = CertificateSettings(
        id=uuid7(),
        company_name=body.company_name or None,
        signer_name=body.signer_name or None,
        signer_title=body.signer_title or None,
        logo_image_id=body.logo_image_id,
        signature_image_id=body.signature_image_id,
        created_by=actor_id,
    )
    db.add(settings)
    await db.flush()
    audit.record(
        db,
        actor_id,
        "certificate_settings.update",
        "certificate_settings",
        settings.id,
        before={"id": str(before.id)} if before else None,
        after=body.model_dump(mode="json", by_alias=True),
    )
    await db.commit()
    return await current(db)


async def upload_image(db: AsyncSession, actor_id: uuid.UUID, data: bytes) -> CertificateImage:
    try:
        image = await run_in_threadpool(certificate_layout.prepare, data)
    except certificate_layout.InvalidImageError as exc:
        raise ProblemError(422, "IMAGE_UNREADABLE", "Không đọc được ảnh") from exc
    digest = hashlib.sha256(image).hexdigest()
    key = f"{IMAGE_PREFIX}{digest[:24]}.png"
    await run_in_threadpool(storage.upload, key, image, certificate_layout.MIME_TYPE)
    asset = await db.scalar(select(MediaAsset).where(MediaAsset.storage_key == key))
    if asset is None:
        asset = MediaAsset(
            id=uuid7(),
            kind=MediaKind.IMAGE,
            storage_key=key,
            mime_type=certificate_layout.MIME_TYPE,
            size_bytes=len(image),
            checksum_sha256=digest,
            status=MediaStatus.READY,
            uploaded_by=actor_id,
        )
        db.add(asset)
        await db.commit()
    return CertificateImage(id=asset.id, url=storage.signed_url(key))
