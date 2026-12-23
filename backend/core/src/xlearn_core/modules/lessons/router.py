"""Tag Lessons: thin HTTP layer. Handler names match operationId."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import captions, lesson_images
from xlearn_core.common.auth.deps import AuthenticatedUser, CurrentUser, require_roles
from xlearn_core.common.db.session import get_session
from xlearn_core.modules.lessons import authoring, checkpoint_authoring, service, slide_authoring
from xlearn_core.modules.lessons.authoring_schemas import (
    AuthoringLesson,
    CheckpointQuestionChoices,
    LessonAttachmentsInput,
    LessonImage,
    LessonPatch,
    LessonSlides,
    LessonSlidesInput,
    LessonVideoInput,
)
from xlearn_core.modules.lessons.schemas import (
    LessonLearnerView,
    LessonPreview,
    SlideDeckLearnerView,
)
from xlearn_shared.problem import ProblemError

router = APIRouter(tags=["Lessons"])

Db = Annotated[AsyncSession, Depends(get_session)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]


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
    user: Instructor,
    db: Db,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
) -> LessonPreview:
    return await service.preview_lesson(db, user, lesson_id)


def _tagged(response: Response, lesson: AuthoringLesson) -> AuthoringLesson:
    response.headers["ETag"] = authoring.etag(lesson.updated_at)
    return lesson


@router.get(
    "/authoring/lessons/{lessonId}",
    operation_id="getAuthoringLesson",
    response_model=AuthoringLesson,
)
async def get_authoring_lesson(
    user: Instructor,
    db: Db,
    response: Response,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
) -> AuthoringLesson:
    return _tagged(response, await authoring.get_lesson(db, user, lesson_id))


@router.patch("/lessons/{lessonId}", operation_id="updateLesson", response_model=AuthoringLesson)
async def update_lesson(
    user: Instructor,
    db: Db,
    response: Response,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
    patch: LessonPatch,
    if_match: Annotated[str, Header()],
) -> AuthoringLesson:
    return _tagged(response, await authoring.update_lesson(db, user, lesson_id, patch, if_match))


@router.put(
    "/lessons/{lessonId}/video", operation_id="setLessonVideo", response_model=AuthoringLesson
)
async def set_lesson_video(
    user: Instructor,
    db: Db,
    response: Response,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
    data: LessonVideoInput,
) -> AuthoringLesson:
    return _tagged(response, await authoring.set_video(db, user, lesson_id, data.media_id))


@router.put(
    "/lessons/{lessonId}/attachments",
    operation_id="setLessonAttachments",
    response_model=AuthoringLesson,
)
async def set_lesson_attachments(
    user: Instructor,
    db: Db,
    response: Response,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
    data: LessonAttachmentsInput,
) -> AuthoringLesson:
    return _tagged(response, await authoring.set_attachments(db, user, lesson_id, data))


@router.post(
    "/lessons/{lessonId}/images",
    operation_id="addLessonImage",
    response_model=LessonImage,
    status_code=201,
)
async def add_lesson_image(
    user: Instructor,
    db: Db,
    request: Request,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
) -> LessonImage:
    data = bytearray()
    async for chunk in request.stream():  # given up as soon as it is over the limit
        data += chunk
        if len(data) > lesson_images.MAX_BYTES:
            raise ProblemError(413, "IMAGE_TOO_LARGE", "Ảnh tối đa 10 MB")
    return await authoring.add_image(db, user, lesson_id, bytes(data))


@router.put(
    "/lessons/{lessonId}/captions",
    operation_id="setLessonCaptions",
    response_model=AuthoringLesson,
)
async def set_lesson_captions(
    user: Instructor,
    db: Db,
    request: Request,
    response: Response,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
    file_name: Annotated[str | None, Query(alias="fileName", max_length=300)] = None,
) -> AuthoringLesson:
    data = bytearray()
    async for chunk in request.stream():  # given up as soon as it is over the limit
        data += chunk
        if len(data) > captions.MAX_BYTES:
            raise ProblemError(413, "CAPTIONS_TOO_LARGE", "Tệp phụ đề tối đa 2 MB")
    view = await authoring.set_captions(db, user, lesson_id, bytes(data), file_name)
    return _tagged(response, view)


@router.delete(
    "/lessons/{lessonId}/captions",
    operation_id="removeLessonCaptions",
    response_model=AuthoringLesson,
)
async def remove_lesson_captions(
    user: Instructor,
    db: Db,
    response: Response,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
) -> AuthoringLesson:
    return _tagged(response, await authoring.set_captions(db, user, lesson_id, None))


@router.delete(
    "/lessons/{lessonId}/video",
    operation_id="dropLessonVideoDraft",
    response_model=AuthoringLesson,
)
async def drop_lesson_video_draft(
    user: Instructor,
    db: Db,
    response: Response,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
) -> AuthoringLesson:
    return _tagged(response, await authoring.set_video(db, user, lesson_id, None))


@router.get(
    "/authoring/lessons/{lessonId}/slides",
    operation_id="getAuthoringSlides",
    response_model=LessonSlides,
)
async def get_authoring_slides(
    user: Instructor, db: Db, lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")]
) -> LessonSlides:
    return await slide_authoring.get_slides(db, user, lesson_id)


@router.put(
    "/lessons/{lessonId}/slides", operation_id="setLessonSlides", response_model=LessonSlides
)
async def set_lesson_slides(
    user: Instructor,
    db: Db,
    lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")],
    data: LessonSlidesInput,
) -> LessonSlides:
    return await slide_authoring.set_slides(db, user, lesson_id, data.media_id)


@router.delete(
    "/lessons/{lessonId}/slides",
    operation_id="dropLessonSlidesDraft",
    response_model=LessonSlides,
)
async def drop_lesson_slides_draft(
    user: Instructor, db: Db, lesson_id: Annotated[uuid.UUID, Path(alias="lessonId")]
) -> LessonSlides:
    return await slide_authoring.drop_draft(db, user, lesson_id)


@router.get(
    "/courses/{courseId}/checkpoint-questions",
    operation_id="listCheckpointQuestions",
    response_model=CheckpointQuestionChoices,
)
async def list_checkpoint_questions(
    user: Instructor,
    db: Db,
    course_id: Annotated[uuid.UUID, Path(alias="courseId")],
    q: Annotated[str | None, Query(max_length=200)] = None,
    topic_id: Annotated[uuid.UUID | None, Query(alias="topicId")] = None,
) -> CheckpointQuestionChoices:
    return await checkpoint_authoring.list_questions(db, user, course_id, q, topic_id)
