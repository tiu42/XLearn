"""Tag Reports (UC-21), for who manages the course; admins pass the role check."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import xlsx
from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.db.models.learning import EnrollmentType
from xlearn_core.common.db.session import get_session
from xlearn_core.modules.reports import service
from xlearn_core.modules.reports.schemas import (
    ComplianceReport,
    ComplianceState,
    CourseOverview,
    LearnerReport,
)

router = APIRouter(tags=["Reports"])
Db = Annotated[AsyncSession, Depends(get_session)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]
CourseId = Annotated[uuid.UUID, Path(alias="courseId")]


def report_filter(
    department_id: Annotated[uuid.UUID | None, Query(alias="departmentId")] = None,
    type: EnrollmentType | None = None,
    joined_from: Annotated[date | None, Query(alias="from")] = None,
    joined_to: Annotated[date | None, Query(alias="to")] = None,
) -> service.ReportFilter:
    return service.ReportFilter(department_id, type, joined_from, joined_to)


Filter = Annotated[service.ReportFilter, Depends(report_filter)]


@router.get(
    "/reports/courses/{courseId}/overview",
    operation_id="getCourseReport",
    response_model=CourseOverview,
)
async def get_course_report(
    user: Instructor, db: Db, course_id: CourseId, flt: Filter
) -> CourseOverview:
    return await service.overview(db, user, course_id, flt)


@router.get(
    "/reports/courses/{courseId}/compliance",
    operation_id="getComplianceReport",
    response_model=ComplianceReport,
)
async def get_compliance_report(
    user: Instructor,
    db: Db,
    course_id: CourseId,
    flt: Filter,
    state: ComplianceState = ComplianceState.OVERDUE,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 20,
) -> ComplianceReport:
    return await service.compliance(db, user, course_id, flt, state, page=page, page_size=page_size)


@router.get(
    "/reports/courses/{courseId}/learners/{userId}",
    operation_id="getLearnerReport",
    response_model=LearnerReport,
)
async def get_learner_report(
    user: Instructor,
    db: Db,
    course_id: CourseId,
    user_id: Annotated[uuid.UUID, Path(alias="userId")],
) -> LearnerReport:
    return await service.learner(db, user, course_id, user_id)


@router.get(
    "/reports/courses/{courseId}/export",
    operation_id="exportCourseReport",
    response_class=Response,
    responses={200: {"content": {xlsx.MEDIA_TYPE: {}}}},
)
async def export_course_report(
    user: Instructor, db: Db, course_id: CourseId, flt: Filter
) -> Response:
    content, title = await service.export(db, user, course_id, flt)
    return xlsx.download(content, title)
