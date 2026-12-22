"""Tag Courses, managing courses (UC-15): thin HTTP layer over authoring.py. Admins pass the
role check and see every course (2.1). Only a training manager creates or copies a course; what
only the owner of a course may do is checked by the services (22/12/2026)."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.course_covers import MAX_BYTES
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.models.content import CourseStatus
from xlearn_core.common.db.session import get_session
from xlearn_core.common.instructors import InstructorsInput
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.modules.courses import (
    authoring,
    duplication,
    instructors,
    publish_requests,
    publishing,
)
from xlearn_core.modules.courses.authoring_repository import AuthoringFilter
from xlearn_core.modules.courses.authoring_schemas import (
    AuthoringCourse,
    AuthoringCoursesPage,
    CourseAttachmentsInput,
    CourseDuplicateInput,
    CourseInput,
    CoursePatch,
    PublishRejectInput,
    PublishRequestInput,
)
from xlearn_core.modules.courses.publishing_schemas import PublishCheck
from xlearn_core.modules.courses.schemas import CourseDetail
from xlearn_shared.problem import ProblemError

router = APIRouter(tags=["Courses"])

Db = Annotated[AsyncSession, Depends(get_session)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]
Manager = Annotated[CurrentUser, Depends(require_roles("TRAINING_MANAGER"))]
CourseId = Annotated[uuid.UUID, Path(alias="courseId")]
RequestId = Annotated[uuid.UUID, Path(alias="requestId")]


def _tagged(response: Response, course: AuthoringCourse) -> AuthoringCourse:
    response.headers["ETag"] = authoring.etag(course.updated_at)
    return course


@router.get(
    "/authoring/courses", operation_id="listAuthoringCourses", response_model=AuthoringCoursesPage
)
async def list_authoring_courses(
    user: Instructor,
    db: Db,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: CourseStatus | None = None,
    category_id: Annotated[uuid.UUID | None, Query(alias="categoryId")] = None,
    scope: Literal["MINE", "ALL"] = "MINE",
    awaiting_approval: Annotated[bool, Query(alias="awaitingApproval")] = False,
) -> AuthoringCoursesPage:
    if not {"TRAINING_MANAGER", "ADMIN"} & user.roles:
        scope = "MINE"  # an instructor only ever sees the courses they teach
    flt = AuthoringFilter(
        q=clean_query(q),
        status=status,
        category_id=category_id,
        scope=scope,
        awaiting_approval=awaiting_approval,
    )
    return await authoring.list_courses(db, user, flt, cursor=cursor, limit=limit)


@router.post(
    "/courses", operation_id="createCourse", response_model=AuthoringCourse, status_code=201
)
async def create_course(
    user: Manager, db: Db, response: Response, data: CourseInput
) -> AuthoringCourse:
    return _tagged(response, await authoring.create_course(db, user, data))


@router.get(
    "/authoring/courses/{courseId}",
    operation_id="getAuthoringCourse",
    response_model=AuthoringCourse,
)
async def get_authoring_course(
    user: Instructor, db: Db, response: Response, course_id: CourseId
) -> AuthoringCourse:
    return _tagged(response, await authoring.get_course(db, user, course_id))


@router.get(
    "/authoring/courses/{courseId}/preview",
    operation_id="previewCourse",
    response_model=CourseDetail,
)
async def preview_course(user: Instructor, db: Db, course_id: CourseId) -> CourseDetail:
    return await authoring.preview(db, user, course_id)


@router.patch("/courses/{courseId}", operation_id="updateCourse", response_model=AuthoringCourse)
async def update_course(
    user: Instructor,
    db: Db,
    response: Response,
    course_id: CourseId,
    patch: CoursePatch,
    if_match: Annotated[str, Header()],
) -> AuthoringCourse:
    return _tagged(response, await authoring.update_course(db, user, course_id, patch, if_match))


@router.delete("/courses/{courseId}", operation_id="deleteCourse", status_code=204)
async def delete_course(user: Instructor, db: Db, course_id: CourseId) -> None:
    await authoring.delete_course(db, user, course_id)


async def _image_body(request: Request) -> bytes:
    """The raw body, given up as soon as it is over the limit."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise ProblemError(413, "COVER_TOO_LARGE", "Ảnh bìa tối đa 5 MB")
    return bytes(data)


@router.put(
    "/courses/{courseId}/attachments",
    operation_id="setCourseAttachments",
    response_model=AuthoringCourse,
)
async def set_course_attachments(
    user: Instructor, db: Db, response: Response, course_id: CourseId, data: CourseAttachmentsInput
) -> AuthoringCourse:
    return _tagged(response, await authoring.set_attachments(db, user, course_id, data))


@router.put(
    "/courses/{courseId}/cover", operation_id="setCourseCover", response_model=AuthoringCourse
)
async def set_course_cover(
    user: Instructor, db: Db, request: Request, response: Response, course_id: CourseId
) -> AuthoringCourse:
    data = await _image_body(request)
    return _tagged(response, await authoring.set_cover(db, user, course_id, data))


@router.delete(
    "/courses/{courseId}/cover", operation_id="removeCourseCover", response_model=AuthoringCourse
)
async def remove_course_cover(
    user: Instructor, db: Db, response: Response, course_id: CourseId
) -> AuthoringCourse:
    return _tagged(response, await authoring.remove_cover(db, user, course_id))


@router.get(
    "/authoring/courses/{courseId}/publish-check",
    operation_id="checkCoursePublishing",
    response_model=PublishCheck,
)
async def check_course_publishing(user: Instructor, db: Db, course_id: CourseId) -> PublishCheck:
    return await publishing.get_check(db, user, course_id)


@router.post(
    "/courses/{courseId}/publish", operation_id="publishCourse", response_model=AuthoringCourse
)
async def publish_course(
    user: Instructor, db: Db, response: Response, course_id: CourseId
) -> AuthoringCourse:
    return _tagged(response, await publishing.publish_course(db, user, course_id))


@router.post(
    "/courses/{courseId}/archive", operation_id="archiveCourse", response_model=AuthoringCourse
)
async def archive_course(
    user: Instructor, db: Db, response: Response, course_id: CourseId
) -> AuthoringCourse:
    return _tagged(response, await authoring.archive_course(db, user, course_id))


@router.post(
    "/courses/{courseId}/unarchive", operation_id="unarchiveCourse", response_model=AuthoringCourse
)
async def unarchive_course(
    user: Instructor, db: Db, response: Response, course_id: CourseId
) -> AuthoringCourse:
    return _tagged(response, await authoring.unarchive_course(db, user, course_id))


@router.post(
    "/courses/{courseId}/duplicate",
    operation_id="duplicateCourse",
    response_model=AuthoringCourse,
    status_code=201,
)
async def duplicate_course(
    user: Manager, db: Db, response: Response, course_id: CourseId, data: CourseDuplicateInput
) -> AuthoringCourse:
    return _tagged(response, await duplication.duplicate_course(db, user, course_id, data))


@router.put(
    "/courses/{courseId}/instructors",
    operation_id="setCourseInstructors",
    response_model=AuthoringCourse,
)
async def set_course_instructors(
    user: Instructor,
    db: Db,
    response: Response,
    course_id: CourseId,
    data: InstructorsInput,
    if_match: Annotated[str, Header()],
) -> AuthoringCourse:
    course = await instructors.set_instructors(db, user, course_id, data, if_match)
    return _tagged(response, course)


@router.post(
    "/courses/{courseId}/publish-requests",
    operation_id="requestCoursePublishing",
    response_model=AuthoringCourse,
    status_code=201,
)
async def request_course_publishing(
    user: Instructor,
    db: Db,
    response: Response,
    course_id: CourseId,
    data: PublishRequestInput,
) -> AuthoringCourse:
    course = await publish_requests.request_publishing(db, user, course_id, data)
    return _tagged(response, course)


@router.post(
    "/course-publish-requests/{requestId}/withdraw",
    operation_id="withdrawPublishRequest",
    response_model=AuthoringCourse,
)
async def withdraw_publish_request(
    user: Instructor, db: Db, response: Response, request_id: RequestId
) -> AuthoringCourse:
    return _tagged(response, await publish_requests.withdraw(db, user, request_id))


@router.post(
    "/course-publish-requests/{requestId}/approve",
    operation_id="approvePublishRequest",
    response_model=AuthoringCourse,
)
async def approve_publish_request(
    user: Instructor,
    db: Db,
    response: Response,
    request_id: RequestId,
    data: PublishRequestInput,
) -> AuthoringCourse:
    return _tagged(response, await publish_requests.approve(db, user, request_id, data))


@router.post(
    "/course-publish-requests/{requestId}/reject",
    operation_id="rejectPublishRequest",
    response_model=AuthoringCourse,
)
async def reject_publish_request(
    user: Instructor,
    db: Db,
    response: Response,
    request_id: RequestId,
    data: PublishRejectInput,
) -> AuthoringCourse:
    return _tagged(response, await publish_requests.reject(db, user, request_id, data))
