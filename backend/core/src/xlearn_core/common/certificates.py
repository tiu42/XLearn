"""Issuing certificates and whether one is still valid (UC-13, 21/12/2026).

The instructor decides whether a course or an exam grants a certificate and for how many
months (UC-15 step 4, UC-20); the system issues it by itself, never by hand:
- a course with ``issues_certificate``, when the enrollment becomes COMPLETED;
- an exam with ``issues_certificate``, when an attempt is passed and the results are
  published: at submit or grading time if they already are, else when they are (UC-20).
Changing those settings later never touches a certificate already issued, nor does renaming
the course, the exam or the learner: title and holder_name are copied at issue time.
Shared by the Learning, Quizzes and Exams modules, which may not import each other.
"""

from __future__ import annotations

import calendar
import enum
import secrets
import string
import uuid
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, and_, case, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import Course
from xlearn_core.common.db.models.core import User
from xlearn_core.common.db.models.exam import Exam, ExamAttempt
from xlearn_core.common.db.models.learning import (
    Certificate,
    CertificateSettings,
    CertificateStatus,
)
from xlearn_core.common.notifications import NotificationType, notify
from xlearn_shared.ids import uuid7

# "Sắp hết hạn" (Figma 318:18797): expires within 30 days.
EXPIRING_SOON = timedelta(days=30)
CODE_ALPHABET = string.ascii_uppercase + string.digits
CODE_LENGTH = 16


class CertificateState(enum.StrEnum):
    ACTIVE = "ACTIVE"
    EXPIRING = "EXPIRING"
    EXPIRED = "EXPIRED"


def state_sql(now: datetime) -> ColumnElement[str]:
    """EXPIRED once past expires_at, EXPIRING within 30 days of it, else ACTIVE (and when it
    never expires)."""
    expires = Certificate.expires_at
    return case(
        (expires.is_(None), CertificateState.ACTIVE.value),
        (expires <= now, CertificateState.EXPIRED.value),
        (expires <= now + EXPIRING_SOON, CertificateState.EXPIRING.value),
        else_=CertificateState.ACTIVE.value,
    )


def state_of(expires_at: datetime | None, now: datetime) -> CertificateState:
    """``state_sql`` for one certificate already read."""
    if expires_at is None:
        return CertificateState.ACTIVE
    if expires_at <= now:
        return CertificateState.EXPIRED
    if expires_at <= now + EXPIRING_SOON:
        return CertificateState.EXPIRING
    return CertificateState.ACTIVE


def add_months(at: datetime, months: int) -> datetime:
    """Same day ``months`` later, or the month's last day (31/1 + 1 month = 28/2 or 29/2)."""
    month0 = at.month - 1 + months
    year, month = at.year + month0 // 12, month0 % 12 + 1
    day = min(at.day, calendar.monthrange(year, month)[1])
    return at.replace(year=year, month=month, day=day)


def new_verification_code() -> str:
    """16 characters A–Z 0–9 (Q-11): about 82 bits, not guessable."""
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


async def issue_for_course(
    db: AsyncSession, user_id: uuid.UUID, course: Course, at: datetime
) -> None:
    """When the user has just completed ``course``. Nothing if the course grants none or
    the user already holds a valid one."""
    if not course.issues_certificate:
        return
    await _insert(
        db,
        {"user_id": user_id, "course_id": course.id},
        title=course.title,
        months=course.certificate_validity_months,
        at=at,
        conflict=(["user_id", "course_id"], Certificate.course_id.is_not(None)),
    )


async def issue_for_exam(db: AsyncSession, exam: Exam, attempt: ExamAttempt, at: datetime) -> None:
    """When ``attempt`` has just been graded. Only a passed attempt of an exam that grants a
    certificate, once the results are published; one per user and exam."""
    published = exam.results_published_at is not None and exam.results_published_at <= at
    if not (exam.issues_certificate and attempt.passed and published):
        return
    await _insert(
        db,
        {"user_id": attempt.user_id, "exam_id": exam.id, "exam_attempt_id": attempt.id},
        title=exam.title,
        months=exam.certificate_validity_months,
        at=at,
        conflict=(["user_id", "exam_id"], Certificate.exam_id.is_not(None)),
    )


async def _insert(
    db: AsyncSession,
    source: dict[str, uuid.UUID],
    *,
    title: str,
    months: int | None,
    at: datetime,
    conflict: tuple[list[str], ColumnElement[bool]],
) -> None:
    columns, source_set = conflict
    certificate_id = uuid7()
    issued = await db.execute(
        insert(Certificate)
        .values(
            id=certificate_id,
            title=title,
            holder_name=select(User.full_name)
            .where(User.id == source["user_id"])
            .scalar_subquery(),
            verification_code=new_verification_code(),
            status=CertificateStatus.VALID,
            # The company-wide layout of the day (UC-22 step 6), kept for this certificate.
            settings_id=select(CertificateSettings.id)
            .where(CertificateSettings.is_active)
            .scalar_subquery(),
            issued_at=at,
            expires_at=add_months(at, months) if months else None,
            **source,
        )
        # Only the partial unique index of valid certificates: a clash of verification
        # codes must still fail rather than lose the certificate.
        .on_conflict_do_nothing(
            index_elements=columns,
            index_where=and_(Certificate.status == CertificateStatus.VALID, source_set),
        )
        .returning(Certificate.id)
    )
    if issued.first() is not None:  # not one already there
        await notify(
            db,
            [source["user_id"]],
            NotificationType.CERTIFICATE_ISSUED,
            f"Bạn đã nhận chứng chỉ “{title}”",
            link=f"/certificates/{certificate_id}",
        )
