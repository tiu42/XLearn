"""Revoking and renewing certificates, and the admin's list of every certificate (22/12/2026,
backlog section 5). Who: the owner of the course or exam the certificate was given for, or an
admin; an invited instructor is told it is the owner's (403), anyone else gets 404."""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time

from sqlalchemy import ColumnElement, case, exists, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.certificates import state_sql
from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.content import Course
from xlearn_core.common.db.models.core import User
from xlearn_core.common.db.models.exam import Exam
from xlearn_core.common.db.models.learning import Certificate, CertificateStatus
from xlearn_core.common.due import VIETNAM, today_in_vietnam
from xlearn_core.common.managed_courses import managed_by, not_owner, owns
from xlearn_core.common.notifications import NotificationType, notify
from xlearn_core.common.pagination import Cursor, PageInfo, after
from xlearn_core.common.question_banks import managed_exam, owned_exam
from xlearn_core.common.schemas import ApiModel
from xlearn_core.modules.learning.schemas import CertificateSource
from xlearn_shared.problem import FieldError, ProblemError


class AdminCertificateState(enum.StrEnum):
    ACTIVE = "ACTIVE"
    EXPIRING = "EXPIRING"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"


class AdminCertificateRow(ApiModel):
    id: uuid.UUID
    holder_name: str
    email: str
    source: CertificateSource
    title: str
    verification_code: str
    issued_at: datetime
    expires_at: datetime | None
    state: AdminCertificateState
    revoked_at: datetime | None
    revoked_reason: str | None


class AdminCertificateCounts(ApiModel):
    all: int
    active: int
    expiring: int
    expired: int
    revoked: int


class AdminCertificatesPage(ApiModel):
    items: list[AdminCertificateRow]
    page: PageInfo
    total_count: int
    counts: AdminCertificateCounts


class RevokeInput(ApiModel):
    reason: str


class RenewInput(ApiModel):
    expires_at: date | None  # the last day it is valid (Vietnam); None: never expires


@dataclass(frozen=True)
class CertificatesFilter:
    q: str | None = None
    state: AdminCertificateState | None = None


def _missing() -> ProblemError:
    return ProblemError(404, "NOT_FOUND", "Không tìm thấy chứng chỉ")


async def may_manage(db: AsyncSession, user: CurrentUser, cert: Certificate) -> bool:
    """Whether ``user`` owns what the certificate was given for (an admin always does)."""
    if "ADMIN" in user.roles:
        return True
    course_id = cert.course_id
    if course_id is None and cert.exam_id is not None:
        course_id = await db.scalar(select(Exam.course_id).where(Exam.id == cert.exam_id))
        if course_id is None:
            return bool(
                await db.scalar(select(exists().where(Exam.id == cert.exam_id, owned_exam(user))))
            )
    return course_id is not None and await owns(db, user, course_id)


async def _teaches(db: AsyncSession, user: CurrentUser, cert: Certificate) -> bool:
    if cert.course_id is not None:
        return bool(
            await db.scalar(select(exists().where(Course.id == cert.course_id, managed_by(user))))
        )
    return bool(
        await db.scalar(select(exists().where(Exam.id == cert.exam_id, managed_exam(user))))
    )


async def _managed(db: AsyncSession, user: CurrentUser, certificate_id: uuid.UUID) -> Certificate:
    cert = await db.scalar(
        select(Certificate).where(Certificate.id == certificate_id).with_for_update()
    )
    if cert is None:
        raise _missing()
    if await may_manage(db, user, cert):
        return cert
    if await _teaches(db, user, cert):
        raise not_owner()
    raise _missing()


async def revoke(
    db: AsyncSession, user: CurrentUser, certificate_id: uuid.UUID, data: RevokeInput
) -> None:
    reason = data.reason.strip()
    if not reason or len(reason) > 500:
        raise ProblemError(
            400,
            "VALIDATION_FAILED",
            "Dữ liệu không hợp lệ",
            errors=[FieldError(field="reason", code="REQUIRED" if not reason else "TOO_LONG")],
        )
    cert = await _managed(db, user, certificate_id)
    if cert.status == CertificateStatus.REVOKED:
        raise ProblemError(409, "CERTIFICATE_REVOKED", "Chứng chỉ đã bị thu hồi")
    cert.status = CertificateStatus.REVOKED
    cert.revoked_at = datetime.now(UTC)
    cert.revoked_by = user.user_id
    cert.revoked_reason = reason
    audit.record(
        db,
        user.user_id,
        "certificate.revoke",
        "certificate",
        cert.id,
        after={"reason": reason, "userId": str(cert.user_id), "title": cert.title},
    )
    await notify(
        db,
        [cert.user_id],
        NotificationType.CERTIFICATE_REVOKED,
        f"Chứng chỉ “{cert.title}” đã bị thu hồi",
        body=f"Lý do: {reason}",
        link="/certificates",
    )
    await db.commit()


async def renew(
    db: AsyncSession, user: CurrentUser, certificate_id: uuid.UUID, data: RenewInput
) -> None:
    """A new last valid day (or none). Same code, same paper."""
    if data.expires_at is not None and data.expires_at < today_in_vietnam():
        raise ProblemError(
            422,
            "EXPIRY_IN_PAST",
            "Ngày hết hạn phải từ hôm nay trở đi",
            errors=[FieldError(field="expiresAt", code="EXPIRY_IN_PAST")],
        )
    cert = await _managed(db, user, certificate_id)
    if cert.status == CertificateStatus.REVOKED:
        raise ProblemError(409, "CERTIFICATE_REVOKED", "Chứng chỉ đã bị thu hồi")
    before = cert.expires_at
    # The end of the last valid day, as the pages show vnDay(expiresAt).
    cert.expires_at = (
        datetime.combine(data.expires_at, time(23, 59, 59), VIETNAM) if data.expires_at else None
    )
    audit.record(
        db,
        user.user_id,
        "certificate.renew",
        "certificate",
        cert.id,
        before={"expiresAt": before.isoformat() if before else None},
        after={"expiresAt": cert.expires_at.isoformat() if cert.expires_at else None},
    )
    await notify(
        db,
        [cert.user_id],
        NotificationType.CERTIFICATE_RENEWED,
        f"Chứng chỉ “{cert.title}” đã được gia hạn",
        body=(
            f"Hiệu lực đến hết ngày {data.expires_at.strftime('%d/%m/%Y')}."
            if data.expires_at
            else "Chứng chỉ không còn thời hạn."
        ),
        link=f"/certificates/{cert.id}",
    )
    await db.commit()


async def list_all(
    db: AsyncSession, flt: CertificatesFilter, *, cursor: str | None, limit: int
) -> AdminCertificatesPage:
    """Every certificate, newest first, for the admin (who sees anyone's, 8.x)."""
    now = datetime.now(UTC)
    state: ColumnElement[str] = case(
        (Certificate.status == CertificateStatus.REVOKED, literal("REVOKED")),
        else_=state_sql(now),
    )
    conditions: list[ColumnElement[bool]] = []
    if flt.q:
        code = flt.q.replace("-", "").replace(" ", "").upper()
        conditions.append(
            or_(
                plain_search(flt.q, Certificate.title, Certificate.holder_name, User.email),
                Certificate.verification_code == code,
            )
        )
    grouped = (
        select(state.label("state"))
        .select_from(Certificate)
        .join(User, User.id == Certificate.user_id)
        .where(*conditions)
        .subquery()
    )
    counts = {
        AdminCertificateState(s): n
        for s, n in await db.execute(
            select(grouped.c.state, func.count()).group_by(grouped.c.state)
        )
    }
    query = (
        select(Certificate, User.email, state)
        .join(User, User.id == Certificate.user_id)
        .where(*conditions)
        .order_by(Certificate.issued_at.desc(), Certificate.id.desc())
        .limit(limit + 1)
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
    last = rows[-1][0] if rows else None
    total = sum(counts.values())
    return AdminCertificatesPage(
        items=[
            AdminCertificateRow(
                id=c.id,
                holder_name=c.holder_name,
                email=email,
                source=CertificateSource.EXAM if c.exam_id else CertificateSource.COURSE,
                title=c.title,
                verification_code=c.verification_code,
                issued_at=c.issued_at,
                expires_at=c.expires_at,
                state=AdminCertificateState(s),
                revoked_at=c.revoked_at,
                revoked_reason=c.revoked_reason,
            )
            for c, email, s in rows
        ],
        page=PageInfo(
            next_cursor=Cursor(0, last.issued_at, last.id).encode() if has_more and last else None,
            has_more=has_more,
        ),
        total_count=counts.get(flt.state, 0) if flt.state else total,
        counts=AdminCertificateCounts(
            all=total,
            active=counts.get(AdminCertificateState.ACTIVE, 0),
            expiring=counts.get(AdminCertificateState.EXPIRING, 0),
            expired=counts.get(AdminCertificateState.EXPIRED, 0),
            revoked=counts.get(AdminCertificateState.REVOKED, 0),
        ),
    )
