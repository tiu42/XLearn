"""My certificates (UC-13), one of them (UC-14) and checking a verification code (UC-14 3a).
Issuing them lives in common/certificates.py, the PDF in certificate_pdf.py."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import certificate_layout
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.certificates import CertificateState, state_of, state_sql
from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.content import Course
from xlearn_core.common.db.models.exam import Exam, ExamAttempt
from xlearn_core.common.db.models.learning import Certificate, CertificateStatus, Enrollment
from xlearn_core.common.pagination import Cursor, PageInfo, after
from xlearn_core.modules.learning import certificate_admin
from xlearn_core.modules.learning.schemas import (
    CertificateCourse,
    CertificateDetail,
    CertificateExam,
    CertificateLayoutView,
    CertificateRevocation,
    CertificateSource,
    CertificateStateCounts,
    CertificateVerification,
    MyCertificateRow,
    MyCertificatesPage,
    VerificationResult,
)
from xlearn_shared.problem import ProblemError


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
                source=_source(c),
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


def _source(cert: Certificate) -> CertificateSource:
    return CertificateSource.EXAM if cert.exam_id else CertificateSource.COURSE


async def own_certificate(
    db: AsyncSession, user: CurrentUser, certificate_id: uuid.UUID
) -> Certificate:
    """A valid certificate of ``user``; an admin reads anyone's, revoked ones too (8.x). Anyone
    else's, a revoked one or none at all answers 404 alike: the holder never sees a revoked one
    in the list either."""
    query = select(Certificate).where(Certificate.id == certificate_id)
    if "ADMIN" not in user.roles:
        query = query.where(
            Certificate.user_id == user.user_id, Certificate.status == CertificateStatus.VALID
        )
    cert = await db.scalar(query)
    if cert is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy chứng chỉ")
    return cert


async def get_certificate(
    db: AsyncSession, user: CurrentUser, certificate_id: uuid.UUID
) -> CertificateDetail:
    """UC-14 for the holder (or an admin), with what it was given for as it is now (SCR-L21)."""
    cert = await own_certificate(db, user, certificate_id)
    user_id = cert.user_id
    now = datetime.now(UTC)
    course = exam = None
    if cert.course_id:
        row = (
            await db.execute(
                select(Course.id, Course.slug, Course.title, Enrollment.progress_pct)
                .outerjoin(
                    Enrollment,
                    (Enrollment.course_id == Course.id) & (Enrollment.user_id == user_id),
                )
                .where(Course.id == cert.course_id)
            )
        ).one()
        course = CertificateCourse(
            id=row.id,
            slug=row.slug,
            title=row.title,
            progress_pct=None if row.progress_pct is None else float(row.progress_pct),
        )
    if cert.exam_id and cert.exam_attempt_id:
        taken = (
            await db.execute(
                select(
                    Exam.title,
                    Exam.results_published_at,
                    ExamAttempt.submitted_at,
                    ExamAttempt.score,
                    ExamAttempt.max_score,
                )
                .join(ExamAttempt, ExamAttempt.exam_id == Exam.id)
                .where(Exam.id == cert.exam_id, ExamAttempt.id == cert.exam_attempt_id)
            )
        ).one()
        published = taken.results_published_at is not None and taken.results_published_at <= now
        exam = CertificateExam(
            id=cert.exam_id,
            title=taken.title,
            attempt_id=cert.exam_attempt_id,
            submitted_at=taken.submitted_at,
            score=float(taken.score) if published and taken.score is not None else None,
            max_score=(
                float(taken.max_score) if published and taken.max_score is not None else None
            ),
        )
    return CertificateDetail(
        id=cert.id,
        source=_source(cert),
        title=cert.title,
        holder_name=cert.holder_name,
        verification_code=cert.verification_code,
        issued_at=cert.issued_at,
        expires_at=cert.expires_at,
        state=state_of(cert.expires_at, now),
        course=course,
        exam=exam,
        layout=layout_view(await certificate_layout.for_certificate(db, cert.settings_id)),
        revoked=CertificateRevocation(at=cert.revoked_at, reason=cert.revoked_reason)
        if cert.status == CertificateStatus.REVOKED and cert.revoked_at
        else None,
        can_manage=await certificate_admin.may_manage(db, user, cert),
    )


def layout_view(layout: certificate_layout.Layout) -> CertificateLayoutView:
    return CertificateLayoutView(
        company_name=layout.company_name,
        signer_name=layout.signer_name,
        signer_title=layout.signer_title,
        logo_url=certificate_layout.url(layout.logo_key),
        signature_url=certificate_layout.url(layout.signature_key),
    )


async def verify_certificate(db: AsyncSession, code: str) -> CertificateVerification:
    """UC-14 3a: any signed-in employee checks a code. A revoked certificate is still told
    apart from an unknown code, so whoever checks it knows it was withdrawn."""
    cert = await db.scalar(select(Certificate).where(Certificate.verification_code == code))
    if cert is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy chứng chỉ")
    if cert.status == CertificateStatus.REVOKED:
        result = VerificationResult.REVOKED
    elif state_of(cert.expires_at, datetime.now(UTC)) == CertificateState.EXPIRED:
        result = VerificationResult.EXPIRED
    else:
        result = VerificationResult.VALID
    return CertificateVerification(
        result=result,
        holder_name=cert.holder_name,
        source=_source(cert),
        title=cert.title,
        issued_at=cert.issued_at,
        expires_at=cert.expires_at,
    )
