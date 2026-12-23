"""Request/response models for tag Media (openapi/paths/lessons-media.yaml)."""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Annotated

from pydantic import ConfigDict, Field

from xlearn_core.common.schemas import ApiModel


class MediaPurpose(StrEnum):
    # A video or a slide file of a lesson, processed by the Content Worker.
    LESSON_MEDIA = "LESSON_MEDIA"
    # A file attached to a course or a lesson for learners to download; never processed.
    ATTACHMENT = "ATTACHMENT"


class MediaUploadInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=300)
    size_bytes: int = Field(ge=1)
    purpose: MediaPurpose = MediaPurpose.LESSON_MEDIA


class MediaUpload(ApiModel):
    media_id: uuid.UUID
    part_size_bytes: int
    part_count: int


class MediaPartsInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    part_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=20)


class MediaPart(ApiModel):
    part_number: int
    url: str


class MediaParts(ApiModel):
    parts: list[MediaPart]
