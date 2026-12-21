"""Tag Courses, the chapters and lessons of a course (UC-16): thin HTTP layer over outline.py.
Every change answers with the whole outline as it is now."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.db.session import get_session
from xlearn_core.modules.courses import outline
from xlearn_core.modules.courses.outline_schemas import (
    AuthoringOutline,
    CreatedLesson,
    LessonInput,
    ModuleInput,
    OutlineOrder,
)

router = APIRouter(tags=["Courses"])

Db = Annotated[AsyncSession, Depends(get_session)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]
CourseId = Annotated[uuid.UUID, Path(alias="courseId")]
ModuleId = Annotated[uuid.UUID, Path(alias="moduleId")]
LessonId = Annotated[uuid.UUID, Path(alias="lessonId")]


@router.get(
    "/authoring/courses/{courseId}/outline",
    operation_id="getAuthoringOutline",
    response_model=AuthoringOutline,
)
async def get_outline(user: Instructor, db: Db, course_id: CourseId) -> AuthoringOutline:
    return await outline.get_outline(db, user, course_id)


@router.put(
    "/courses/{courseId}/outline", operation_id="reorderOutline", response_model=AuthoringOutline
)
async def reorder_outline(
    user: Instructor, db: Db, course_id: CourseId, data: OutlineOrder
) -> AuthoringOutline:
    return await outline.reorder(db, user, course_id, data)


@router.post(
    "/courses/{courseId}/modules",
    operation_id="createModule",
    response_model=AuthoringOutline,
    status_code=201,
)
async def create_module(
    user: Instructor, db: Db, course_id: CourseId, data: ModuleInput
) -> AuthoringOutline:
    return await outline.create_module(db, user, course_id, data)


@router.patch("/modules/{moduleId}", operation_id="updateModule", response_model=AuthoringOutline)
async def update_module(
    user: Instructor, db: Db, module_id: ModuleId, data: ModuleInput
) -> AuthoringOutline:
    return await outline.rename_module(db, user, module_id, data)


@router.delete("/modules/{moduleId}", operation_id="deleteModule", response_model=AuthoringOutline)
async def delete_module(user: Instructor, db: Db, module_id: ModuleId) -> AuthoringOutline:
    return await outline.delete_module(db, user, module_id)


@router.post(
    "/modules/{moduleId}/lessons",
    operation_id="createLesson",
    response_model=CreatedLesson,
    status_code=201,
)
async def create_lesson(
    user: Instructor, db: Db, module_id: ModuleId, data: LessonInput
) -> CreatedLesson:
    return CreatedLesson(id=await outline.create_lesson(db, user, module_id, data))


@router.delete("/lessons/{lessonId}", operation_id="deleteLesson", response_model=AuthoringOutline)
async def delete_lesson(user: Instructor, db: Db, lesson_id: LessonId) -> AuthoringOutline:
    return await outline.delete_lesson(db, user, lesson_id)


@router.post(
    "/lessons/{lessonId}/restore",
    operation_id="restoreLesson",
    response_model=AuthoringOutline,
)
async def restore_lesson(user: Instructor, db: Db, lesson_id: LessonId) -> AuthoringOutline:
    return await outline.restore_lesson(db, user, lesson_id)
