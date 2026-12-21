"""Tag Media: thin HTTP layer. Handler names match operationId."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.db.session import get_session
from xlearn_core.common.media import MediaAssetView
from xlearn_core.modules.media import service
from xlearn_core.modules.media.schemas import (
    MediaParts,
    MediaPartsInput,
    MediaUpload,
    MediaUploadInput,
)

router = APIRouter(tags=["Media"])

Db = Annotated[AsyncSession, Depends(get_session)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]
MediaId = Annotated[uuid.UUID, Path(alias="mediaId")]


@router.post("/media", operation_id="createUpload", response_model=MediaUpload, status_code=201)
async def create_upload(user: Instructor, db: Db, data: MediaUploadInput) -> MediaUpload:
    return await service.create_upload(db, user, data)


@router.post("/media/{mediaId}/parts", operation_id="signUploadParts", response_model=MediaParts)
async def sign_upload_parts(
    user: Instructor, db: Db, media_id: MediaId, data: MediaPartsInput
) -> MediaParts:
    return await service.sign_parts(db, user, media_id, data)


@router.post(
    "/media/{mediaId}/complete",
    operation_id="completeUpload",
    response_model=MediaAssetView,
    status_code=202,
)
async def complete_upload(user: Instructor, db: Db, media_id: MediaId) -> MediaAssetView:
    return await service.complete_upload(db, user, media_id)


@router.get("/media/{mediaId}", operation_id="getMedia", response_model=MediaAssetView)
async def get_media(user: Instructor, db: Db, media_id: MediaId) -> MediaAssetView:
    return await service.get_media(db, user, media_id)


@router.delete("/media/{mediaId}", operation_id="cancelUpload", status_code=204)
async def cancel_upload(user: Instructor, db: Db, media_id: MediaId) -> None:
    await service.cancel_upload(db, user, media_id)
