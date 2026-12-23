"""Tag Enrollment & Progress, the learners of a course (UC-15 step 7): thin HTTP layer over
assignments.py, for who teaches the course. Admins pass the role check (2.1)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import xlsx
from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.models.learning import EnrollmentType
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.modules.learning import assignments
from xlearn_core.modules.learning.learner_repository import LearnersFilter
from xlearn_core.modules.learning.learner_schemas import (
    AssignableUser,
    AssignLearnersInput,
    AssignLearnersResult,
    CourseLearner,
    CourseLearnersPage,
    DueDateInput,
    LearnerState,
    RemoveLearnerInput,
)

router = APIRouter(tags=["Enrollment & Progress"])

Db = Annotated[AsyncSession, Depends(get_session)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]
CourseId = Annotated[uuid.UUID, Path(alias="courseId")]
EnrollmentId = Annotated[uuid.UUID, Path(alias="enrollmentId")]
SearchParam = Annotated[str | None, Query(max_length=100)]


@router.get(
    "/courses/{courseId}/learners",
    operation_id="listCourseLearners",
    response_model=CourseLearnersPage,
)
async def list_course_learners(
    user: Instructor,
    db: Db,
    course_id: CourseId,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: SearchParam = None,
    state: LearnerState | None = None,
    department_id: Annotated[uuid.UUID | None, Query(alias="departmentId")] = None,
    type: EnrollmentType | None = None,
) -> CourseLearnersPage:
    flt = LearnersFilter(q=clean_query(q), state=state, department_id=department_id, type=type)
    return await assignments.list_learners(db, user, course_id, flt, cursor=cursor, limit=limit)


@router.get(
    "/courses/{courseId}/learners/export",
    operation_id="exportCourseLearners",
    response_class=Response,
    responses={200: {"content": {xlsx.MEDIA_TYPE: {}}}},
)
async def export_course_learners(
    user: Instructor,
    db: Db,
    course_id: CourseId,
    q: SearchParam = None,
    state: LearnerState | None = None,
    department_id: Annotated[uuid.UUID | None, Query(alias="departmentId")] = None,
    type: EnrollmentType | None = None,
) -> Response:
    flt = LearnersFilter(q=clean_query(q), state=state, department_id=department_id, type=type)
    content, title = await assignments.export_learners(db, user, course_id, flt)
    return xlsx.download(content, title)


@router.get(
    "/courses/{courseId}/assignable-users",
    operation_id="listAssignableUsers",
    response_model=list[AssignableUser],
)
async def list_assignable_users(
    user: Instructor,
    db: Db,
    course_id: CourseId,
    q: SearchParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
) -> list[AssignableUser]:
    return await assignments.list_assignable(db, user, course_id, clean_query(q), limit=limit)


@router.post(
    "/courses/{courseId}/assignments",
    operation_id="assignLearners",
    response_model=AssignLearnersResult,
    status_code=201,
)
async def assign_learners(
    user: Instructor, db: Db, course_id: CourseId, data: AssignLearnersInput
) -> AssignLearnersResult:
    return await assignments.assign_learners(db, user, course_id, data)


@router.post(
    "/courses/{courseId}/assignments/preview",
    operation_id="previewAssignment",
    response_model=AssignLearnersResult,
)
async def preview_assignment(
    user: Instructor, db: Db, course_id: CourseId, data: AssignLearnersInput
) -> AssignLearnersResult:
    return await assignments.preview_assignment(db, user, course_id, data)


@router.patch(
    "/enrollments/{enrollmentId}", operation_id="updateEnrollment", response_model=CourseLearner
)
async def update_enrollment(
    user: Instructor, db: Db, enrollment_id: EnrollmentId, data: DueDateInput
) -> CourseLearner:
    return await assignments.set_due_date(db, user, enrollment_id, data.due_date)


@router.post(
    "/enrollments/{enrollmentId}/remove",
    operation_id="removeLearner",
    response_model=CourseLearner,
)
async def remove_learner(
    user: Instructor, db: Db, enrollment_id: EnrollmentId, data: RemoveLearnerInput
) -> CourseLearner:
    return await assignments.remove_learner(db, user, enrollment_id, data.reason)
