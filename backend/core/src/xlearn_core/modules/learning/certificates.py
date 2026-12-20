"""My certificates (UC-13). Issuing them lives in common/certificates.py."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.certificates import CertificateState, state_sql
from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.learning import Certificate, CertificateStatus
from xlearn_core.common.pagination import Cursor, PageInfo, after
from xlearn_core.modules.learning.schemas import (
    CertificateSource,
    CertificateStateCounts,
    MyCertificateRow,
    MyCertificatesPage,
)


@dataclass(frozen=True)
class MyCertificatesFilter:
    q: str | None = None
    state: CertificateState | None = None


async def list_my_certificates(
    db: AsyncSession,
    user_id: uuid.UUID,
    flt: MyCertificatesFilter,
    *,
    cursor: str | None,
    limit: int,
) -> MyCertificatesPage:
    """Newest first. A revoked certificate is not shown. The counts per state ignore
    ``flt.state``, for the tabs."""
    now = datetime.now(UTC)
    state = state_sql(now)
    conditions = [Certificate.user_id == user_id, Certificate.status == CertificateStatus.VALID]
    if flt.q:
        conditions.append(plain_search(flt.q, Certificate.title))

    grouped = select(state.label("state")).where(*conditions).subquery()
    counts = {
        CertificateState(s): n
        for s, n in await db.execute(
            select(grouped.c.state, func.count()).group_by(grouped.c.state)
        )
    }

    # One rank: the cursor's rank is always 0.
    query = (
        select(Certificate, state)
        .where(*conditions)
        .order_by(Certificate.issued_at.desc(), Certificate.id.desc())
        .limit(limit + 1)  # one extra row tells whether there is a next page
    )
    if flt.state:
        query = query.where(state == literal(flt.state.value))
    if cursor:
        query = query.where(
            after(
                Cursor.decode(cursor),
                literal(0),
                Certificate.__table__.c.issued_at,
                Certificate.__table__.c.id,
            )
        )
    rows = (await db.execute(query)).all()
    has_more = len(rows) > limit
    rows = rows[:limit]

    total = sum(counts.values())
    last = rows[-1][0] if rows else None
    return MyCertificatesPage(
        items=[
            MyCertificateRow(
                id=c.id,
                source=CertificateSource.EXAM if c.exam_id else CertificateSource.COURSE,
                title=c.title,
                course_id=c.course_id,
                exam_id=c.exam_id,
                issued_at=c.issued_at,
                expires_at=c.expires_at,
                state=CertificateState(s),
            )
            for c, s in rows
        ],
        page=PageInfo(
            next_cursor=Cursor(0, last.issued_at, last.id).encode() if has_more and last else None,
            has_more=has_more,
        ),
        total_count=counts.get(flt.state, 0) if flt.state else total,
        counts=CertificateStateCounts(
            all=total,
            active=counts.get(CertificateState.ACTIVE, 0),
            expiring=counts.get(CertificateState.EXPIRING, 0),
            expired=counts.get(CertificateState.EXPIRED, 0),
        ),
    )
