"""Tag Courses, the chapters and lessons of a course (UC-16): thin HTTP layer over outline.py."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Response
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.db.session import get_session
from xlearn_core.modules.courses import outline
from xlearn_core.modules.courses.outline_schemas import AuthoringOutline, OutlineInput

router = APIRouter(tags=["Courses"])

Db = Annotated[AsyncSession, Depends(get_session)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]
CourseId = Annotated[uuid.UUID, Path(alias="courseId")]


def _tagged(response: Response, view: AuthoringOutline) -> AuthoringOutline:
    response.headers["ETag"] = outline.etag(view)
    return view


@router.get(
    "/authoring/courses/{courseId}/outline",
    operation_id="getAuthoringOutline",
    response_model=AuthoringOutline,
)
async def get_outline(
    user: Instructor, db: Db, response: Response, course_id: CourseId
) -> AuthoringOutline:
    return _tagged(response, await outline.get_outline(db, user, course_id))


@router.put(
    "/courses/{courseId}/outline", operation_id="saveOutline", response_model=AuthoringOutline
)
async def save_outline(
    user: Instructor,
    db: Db,
    response: Response,
    course_id: CourseId,
    data: OutlineInput,
    if_match: Annotated[str, Header()],
) -> AuthoringOutline:
    return _tagged(response, await outline.save_outline(db, user, course_id, data, if_match))
