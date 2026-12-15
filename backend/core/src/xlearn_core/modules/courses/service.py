"""Course catalog (UC-02 step 2)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.course_queries import count_lessons, instructor_names
from xlearn_core.common.due import due_state, today_in_vietnam
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.modules.courses import repository
from xlearn_core.modules.courses.repository import CatalogFilter
from xlearn_core.modules.courses.schemas import CatalogPage, CategoryOut, CourseCard


async def list_categories(db: AsyncSession) -> list[CategoryOut]:
    return [
        CategoryOut(
            id=c.id, parent_id=c.parent_id, name=c.name, slug=c.slug, sort_order=c.sort_order
        )
        for c in await repository.list_categories(db)
    ]


async def list_catalog(
    db: AsyncSession, user_id: uuid.UUID, flt: CatalogFilter, *, cursor: str | None, limit: int
) -> CatalogPage:
    rows, total = await repository.list_catalog(
        db,
        user_id,
        flt,
        cursor=Cursor.decode(cursor) if cursor else None,
        limit=limit + 1,  # one extra row tells whether there is a next page
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    ids = [r.course.id for r in rows]
    lessons = await count_lessons(db, ids)
    instructors = await instructor_names(db, ids)
    today = today_in_vietnam()
    return CatalogPage(
        items=[
            CourseCard(
                id=r.course.id,
                slug=r.course.slug,
                title=r.course.title,
                short_description=r.course.short_description,
                cover_url=None,  # until the Media module can sign URLs (UC-15)
                category_id=r.course.category_id,
                level=r.course.level,
                estimated_minutes=r.course.estimated_minutes,
                lesson_count=lessons.get(r.course.id, 0),
                instructor_names=instructors.get(r.course.id, []),
                enrolled=r.enrollment is not None,
                enrollment_type=r.enrollment.type if r.enrollment else None,
                progress_pct=float(r.enrollment.progress_pct) if r.enrollment else None,
                due_date=r.enrollment.due_date if r.enrollment else None,
                due_state=due_state(r.enrollment, today),
            )
            for r in rows
        ],
        page=PageInfo(
            next_cursor=rows[-1].cursor.encode() if has_more else None, has_more=has_more
        ),
        total_count=total,
    )
