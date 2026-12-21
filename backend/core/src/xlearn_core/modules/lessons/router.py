"""Tag Lessons: thin HTTP layer. Handler names match operationId."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser, CurrentUser, require_roles
from xlearn_core.common.db.session import get_session
from xlearn_core.modules.lessons import service
from xlearn_core.modules.lessons.schemas import (
    LessonLearnerView,
    LessonPreview,
    SlideDeckLearnerView,
)

router = APIRouter(tags=["Lessons"])

Db = Annotated[AsyncSession, Depends(get_session)]


@router.get("/lessons/{lessonId}", operation_id="getLesson", response_model=LessonLearnerView)
async def get_lesson(
    user: AuthenticatedUser, db: Db, lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")]
) -> LessonLearnerView:
    return await service.get_lesson(db, user.user_id, lesson_id)


@router.get(
    "/lessons/{lessonId}/slides",
    operation_id="getLessonSlides",
    response_model=SlideDeckLearnerView,
)
async def get_lesson_slides(
    user: AuthenticatedUser, db: Db, lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")]
) -> SlideDeckLearnerView:
    return await service.get_lesson_slides(db, user.user_id, lesson_id)


@router.get(
    "/authoring/lessons/{lessonId}/preview",
    operation_id="previewLesson",
    response_model=LessonPreview,
)
async def preview_lesson(
    user: Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))],
    db: Db,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
) -> LessonPreview:
    return await service.preview_lesson(db, user, lesson_id)
