"""My exams (UC-09). Exams never call AI (NFR-AI-08)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.modules.exams import repository
from xlearn_core.modules.exams.repository import MyExamsFilter
from xlearn_core.modules.exams.schemas import ExamState, ExamStateCounts, MyExamRow, MyExamsPage


async def list_my_exams(
    db: AsyncSession,
    user_id: uuid.UUID,
    flt: MyExamsFilter,
    *,
    cursor: str | None,
    limit: int,
) -> MyExamsPage:
    rows, counts = await repository.list_my_exams(
        db,
        user_id,
        flt,
        now=datetime.now(UTC),
        cursor=Cursor.decode(cursor) if cursor else None,
        limit=limit + 1,  # one extra row tells whether there is a next page
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    total = sum(counts.values())
    return MyExamsPage(
        items=[
            MyExamRow(
                id=r.exam.id,
                title=r.exam.title,
                course_code=r.course_code,
                state=r.state,
                open_at=r.exam.open_at,
                close_at=r.exam.close_at,
                duration_minutes=r.exam.duration_minutes + r.extra_minutes,
                question_count=r.question_count,
                max_attempts=r.exam.max_attempts + r.extra_attempts,
                attempts_used=r.attempts_used,
            )
            for r in rows
        ],
        page=PageInfo(
            next_cursor=rows[-1].cursor.encode() if has_more else None, has_more=has_more
        ),
        total_count=counts.get(flt.state, 0) if flt.state else total,
        counts=ExamStateCounts(
            all=total,
            upcoming=counts.get(ExamState.UPCOMING, 0),
            ongoing=counts.get(ExamState.ONGOING, 0),
            ended=counts.get(ExamState.ENDED, 0),
        ),
    )
