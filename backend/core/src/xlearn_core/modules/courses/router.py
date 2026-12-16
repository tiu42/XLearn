"""Tag Courses: thin HTTP layer over service.py. Handler names match operationId."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.models.content import CourseLevel
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.modules.courses import service
from xlearn_core.modules.courses.repository import CatalogFilter
from xlearn_core.modules.courses.schemas import CatalogPage, CategoryOut, CourseDetail

router = APIRouter(tags=["Courses"])

Db = Annotated[AsyncSession, Depends(get_session)]


@router.get("/catalog/courses", operation_id="listCatalogCourses", response_model=CatalogPage)
async def list_catalog_courses(
    user: AuthenticatedUser,
    db: Db,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Annotated[str | None, Query(max_length=100)] = None,
    category_id: Annotated[uuid.UUID | None, Query(alias="categoryId")] = None,
    level: CourseLevel | None = None,
    max_minutes: Annotated[int | None, Query(alias="maxMinutes", ge=1, le=100_000)] = None,
) -> CatalogPage:
    flt = CatalogFilter(
        q=clean_query(q), category_id=category_id, level=level, max_minutes=max_minutes
    )
    return await service.list_catalog(db, user.user_id, flt, cursor=cursor, limit=limit)


@router.get("/course-slugs/{slug}", operation_id="getCourseBySlug", response_model=CourseDetail)
async def get_course_by_slug(
    user: AuthenticatedUser, db: Db, slug: Annotated[str, Path(max_length=160)]
) -> CourseDetail:
    return await service.get_course_by_slug(db, user.user_id, slug)


@router.get("/categories", operation_id="listCategories", response_model=list[CategoryOut])
async def list_categories(_: AuthenticatedUser, db: Db) -> list[CategoryOut]:
    return await service.list_categories(db)
