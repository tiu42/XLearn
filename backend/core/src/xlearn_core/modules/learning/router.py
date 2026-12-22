"""Tag Enrollment & Progress: thin HTTP layer. Handler names match operationId."""

from __future__ import annotations

import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import certificate_layout, storage
from xlearn_core.common.auth.deps import AuthenticatedUser, CurrentUser, require_roles
from xlearn_core.common.certificates import CertificateState
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.models.learning import EnrollmentType, ProgressStatus
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.modules.learning import (
    certificate_admin,
    certificate_pdf,
    certificate_settings,
    certificates,
    events,
    service,
)
from xlearn_core.modules.learning.certificates import MyCertificatesFilter
from xlearn_core.modules.learning.repository import MyEnrollmentsFilter
from xlearn_core.modules.learning.schemas import (
    CertificateDetail,
    CertificateImage,
    CertificateSettingsInput,
    CertificateSettingsOut,
    CertificateVerification,
    EnrollmentOut,
    LearningEventBatch,
    LearningEventResult,
    MyCertificatesPage,
    MyEnrollmentsPage,
)
from xlearn_core.settings import get_settings
from xlearn_shared.problem import ProblemError

router = APIRouter(tags=["Enrollment & Progress"])

Db = Annotated[AsyncSession, Depends(get_session)]


@router.get("/me/enrollments", operation_id="listMyEnrollments", response_model=MyEnrollmentsPage)
async def list_my_enrollments(
    user: AuthenticatedUser,
    db: Db,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: ProgressStatus | None = None,
    type: EnrollmentType | None = None,
) -> MyEnrollmentsPage:
    flt = MyEnrollmentsFilter(q=clean_query(q), status=status, type=type)
    return await service.list_my_enrollments(db, user.user_id, flt, cursor=cursor, limit=limit)


@router.post(
    "/courses/{courseId}/enrollments",
    operation_id="enrollCourse",
    response_model=EnrollmentOut,
    status_code=201,
)
async def enroll_course(
    user: AuthenticatedUser,
    db: Db,
    response: Response,
    course_id: Annotated[uuid.UUID, Path(alias="courseId")],
) -> EnrollmentOut:
    enrollment, created = await service.enroll(db, user.user_id, course_id)
    if not created:
        response.status_code = 200
    return enrollment


@router.post(
    "/learning-events", operation_id="postLearningEvents", response_model=LearningEventResult
)
async def post_learning_events(
    user: AuthenticatedUser, db: Db, batch: LearningEventBatch
) -> LearningEventResult:
    return await events.record(db, user.user_id, batch.events)


@router.get(
    "/me/certificates", operation_id="listMyCertificates", response_model=MyCertificatesPage
)
async def list_my_certificates(
    user: AuthenticatedUser,
    db: Db,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Annotated[str | None, Query(max_length=100)] = None,
    state: CertificateState | None = None,
) -> MyCertificatesPage:
    flt = MyCertificatesFilter(q=clean_query(q), state=state)
    return await certificates.list_my_certificates(
        db, user.user_id, flt, cursor=cursor, limit=limit
    )


CertificateId = Annotated[uuid.UUID, Path(alias="certificateId")]


@router.get(
    "/certificates/{certificateId}",
    operation_id="getCertificate",
    response_model=CertificateDetail,
)
async def get_certificate(
    user: AuthenticatedUser, db: Db, certificate_id: CertificateId
) -> CertificateDetail:
    return await certificates.get_certificate(db, user, certificate_id)


async def _image_bytes(key: str | None) -> bytes | None:
    return await run_in_threadpool(storage.download, key) if key else None


@router.get(
    "/certificates/{certificateId}/pdf",
    operation_id="downloadCertificatePdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def download_certificate_pdf(
    user: AuthenticatedUser, db: Db, certificate_id: CertificateId
) -> Response:
    detail = await certificates.get_certificate(db, user, certificate_id)
    score = None
    if detail.exam and detail.exam.score is not None and detail.exam.max_score is not None:
        score = f"{detail.exam.score:g}/{detail.exam.max_score:g}"
    web = get_settings().public_web_url.rstrip("/")
    cert = await certificates.own_certificate(db, user, certificate_id)
    layout = await certificate_layout.for_certificate(db, cert.settings_id)
    logo = await _image_bytes(layout.logo_key)
    signature = await _image_bytes(layout.signature_key)
    paper = certificate_pdf.CertificatePaper(
        holder_name=detail.holder_name,
        title=detail.title,
        from_exam=detail.exam is not None,
        issued_at=detail.issued_at,
        expires_at=detail.expires_at,
        expired=detail.state == CertificateState.EXPIRED,
        verification_code=detail.verification_code,
        verify_url=f"{web}/certificates/verify?code={certificate_pdf.grouped_code(detail.verification_code)}",
        score=score,
        company_name=layout.company_name,
        signer_name=layout.signer_name,
        signer_title=layout.signer_title,
        logo=logo,
        signature=signature,
    )
    content = await run_in_threadpool(certificate_pdf.render, paper)
    name = certificate_pdf.file_name(detail.title)
    return Response(
        content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"; '
            f"filename*=UTF-8''{quote(name)}",
            "Cache-Control": "private, no-store",
        },
    )


Teaching = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]


@router.post(
    "/certificates/{certificateId}/revoke",
    operation_id="revokeCertificate",
    status_code=204,
    response_class=Response,
)
async def revoke_certificate(
    user: Teaching, db: Db, certificate_id: CertificateId, body: certificate_admin.RevokeInput
) -> Response:
    await certificate_admin.revoke(db, user, certificate_id, body)
    return Response(status_code=204)


@router.post(
    "/certificates/{certificateId}/renew",
    operation_id="renewCertificate",
    status_code=204,
    response_class=Response,
)
async def renew_certificate(
    user: Teaching, db: Db, certificate_id: CertificateId, body: certificate_admin.RenewInput
) -> Response:
    await certificate_admin.renew(db, user, certificate_id, body)
    return Response(status_code=204)


@router.get(
    "/certificates",
    operation_id="listCertificates",
    response_model=certificate_admin.AdminCertificatesPage,
)
async def list_certificates(
    user: Annotated[CurrentUser, Depends(require_roles("ADMIN"))],
    db: Db,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Annotated[str | None, Query(max_length=200)] = None,
    state: certificate_admin.AdminCertificateState | None = None,
) -> certificate_admin.AdminCertificatesPage:
    flt = certificate_admin.CertificatesFilter(q=clean_query(q), state=state)
    return await certificate_admin.list_all(db, flt, cursor=cursor, limit=limit)


@router.get(
    "/certificate-verifications/{code}",
    operation_id="verifyCertificate",
    response_model=CertificateVerification,
)
async def verify_certificate(
    user: AuthenticatedUser,
    db: Db,
    code: Annotated[str, Path(pattern="^[A-Z0-9]{16}$")],
) -> CertificateVerification:
    return await certificates.verify_certificate(db, code)


# ---------- SCR-A10 Mẫu chứng chỉ (UC-22 step 6)

Admin = Annotated[CurrentUser, Depends(require_roles("ADMIN"))]


@router.get(
    "/certificate-settings",
    operation_id="getCertificateSettings",
    response_model=CertificateSettingsOut,
    tags=["Administration"],
)
async def get_certificate_settings(_: Admin, db: Db) -> CertificateSettingsOut:
    return await certificate_settings.current(db)


@router.put(
    "/certificate-settings",
    operation_id="saveCertificateSettings",
    response_model=CertificateSettingsOut,
    tags=["Administration"],
)
async def save_certificate_settings(
    user: Admin, db: Db, body: CertificateSettingsInput
) -> CertificateSettingsOut:
    return await certificate_settings.save(db, user.user_id, body)


@router.post(
    "/certificate-images",
    operation_id="uploadCertificateImage",
    response_model=CertificateImage,
    status_code=201,
    tags=["Administration"],
)
async def upload_certificate_image(user: Admin, db: Db, request: Request) -> CertificateImage:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > certificate_layout.MAX_BYTES:
            raise ProblemError(413, "IMAGE_TOO_LARGE", "Ảnh tối đa 2 MB")
    return await certificate_settings.upload_image(db, user.user_id, bytes(data))
