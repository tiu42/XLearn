"""Revoking and renewing certificates, and the admin seeing anyone's (backlog section 5)."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any

from course_world import EMAIL, World, make_admin, sign_in, with_role
from test_certificates_api import NOW, certificate
from test_course_management_api import teaches
from test_course_outline_api import ok, refused, scalar
from test_course_outline_api import teach as teach
from test_course_teaching_api import rows

from xlearn_core.common.due import today_in_vietnam

TEACHER = "gv@x.internal"


def course_certificate(world: World) -> tuple[uuid.UUID, uuid.UUID]:
    course = teaches(world, world.course("An toàn thông tin"))
    world.enroll(course, user_id=world.learner, status="COMPLETED")
    cert = certificate(
        world, "An toàn thông tin", course_id=course, expires_in_days=10, verification_code="A" * 16
    )
    return course, cert


def revoke(world: World, cert: uuid.UUID, reason: str = "Gian lận khi làm bài") -> Any:
    return world.client.post(f"/certificates/{cert}/revoke", json={"reason": reason})


def renew(world: World, cert: uuid.UUID, expires: date | None) -> Any:
    return world.client.post(
        f"/certificates/{cert}/renew",
        json={"expiresAt": expires.isoformat() if expires else None},
    )


def done(res: Any) -> None:
    assert res.status_code == 204, res.text


def test_revoking(teach: World) -> None:
    course, cert = course_certificate(teach)
    refused(revoke(teach, cert, "  "), 400, "VALIDATION_FAILED")
    done(revoke(teach, cert))
    res = teach.client.get(f"/certificate-verifications/{'A' * 16}")
    assert ok(res)["result"] == "REVOKED"
    refused(revoke(teach, cert), 409, "CERTIFICATE_REVOKED")
    refused(renew(teach, cert, None), 409, "CERTIFICATE_REVOKED")
    [row] = rows(
        teach,
        "SELECT status, revoked_reason, revoked_by FROM learning.certificates WHERE id = :c",
        c=cert,
    )
    assert (row["status"], row["revoked_reason"]) == ("REVOKED", "Gian lận khi làm bài")
    assert row["revoked_by"] == teach.instructor
    notes = rows(
        teach,
        "SELECT type, body FROM ops.notifications WHERE user_id = :u",
        u=teach.learner,
    )
    assert [(n["type"], n["body"]) for n in notes] == [
        ("CERTIFICATE_REVOKED", "Lý do: Gian lận khi làm bài")
    ]
    assert scalar(teach, "SELECT count(*) FROM ops.audit_logs WHERE action = 'certificate.revoke'")
    # The holder no longer sees it.
    sign_in(teach, EMAIL)
    refused(teach.client.get(f"/certificates/{cert}"), 404, "NOT_FOUND")
    assert teach.get("/me/certificates")["totalCount"] == 0
    # The learner report shows it revoked, without actions.
    sign_in(teach, TEACHER)
    [line] = teach.get(f"/reports/courses/{course}/learners/{teach.learner}")["certificates"]
    assert (line["state"], line["revokedReason"], line["canManage"]) == (
        "REVOKED",
        "Gian lận khi làm bài",
        False,
    )


def test_renewing(teach: World) -> None:
    _, cert = course_certificate(teach)
    yesterday = today_in_vietnam() - timedelta(days=1)
    refused(renew(teach, cert, yesterday), 422, "EXPIRY_IN_PAST")
    later = today_in_vietnam() + timedelta(days=400)
    done(renew(teach, cert, later))
    sign_in(teach, EMAIL)
    detail = teach.get(f"/certificates/{cert}")
    assert detail["expiresAt"].startswith(later.isoformat())  # 23:59:59 that day in Vietnam
    assert (detail["state"], detail["canManage"]) == ("ACTIVE", False)
    sign_in(teach, TEACHER)
    done(renew(teach, cert, None))
    expires = scalar(teach, "SELECT expires_at FROM learning.certificates WHERE id = :c", c=cert)
    assert expires is None
    [note, *_] = rows(
        teach,
        "SELECT type, body FROM ops.notifications WHERE user_id = :u ORDER BY created_at DESC",
        u=teach.learner,
    )
    assert (note["type"], note["body"]) == ("CERTIFICATE_RENEWED", "Chứng chỉ không còn thời hạn.")


def test_who_may_revoke_or_renew(teach: World) -> None:
    course, cert = course_certificate(teach)
    sign_in(teach, EMAIL)
    refused(revoke(teach, cert), 403, "FORBIDDEN")
    invited = teach.user("gv2@x.internal", "Giảng Viên Mời")
    with_role(teach, invited, "INSTRUCTOR")
    teach.execute(
        "INSERT INTO content.course_instructors (course_id, user_id, is_owner, assigned_by)"
        " VALUES (:c, :u, false, :u)",
        c=course,
        u=invited,
    )
    sign_in(teach, "gv2@x.internal")
    refused(revoke(teach, cert), 403, "NOT_COURSE_OWNER")
    stranger = teach.user("gv3@x.internal", "Giảng Viên Khác")
    with_role(teach, stranger, "INSTRUCTOR")
    sign_in(teach, "gv3@x.internal")
    refused(revoke(teach, cert), 404, "NOT_FOUND")
    refused(renew(teach, uuid.uuid4(), None), 404, "NOT_FOUND")
    make_admin(teach)
    done(renew(teach, cert, None))
    done(revoke(teach, cert))


def test_an_admin_sees_every_certificate(teach: World) -> None:
    _, cert = course_certificate(teach)
    other = certificate(
        teach,
        "Phòng cháy",
        user=teach.user("khac@x.internal", "Người Khác"),
        issued_days_ago=3,
        expires_in_days=-1,
    )
    revoked = certificate(
        teach,
        "Đã thu hồi",
        issued_days_ago=20,
        status="REVOKED",
        revoked_at=NOW,
        revoked_by=teach.instructor,
        revoked_reason="Sai",
    )
    refused(teach.client.get("/certificates"), 403, "FORBIDDEN")
    make_admin(teach)
    page = teach.get("/certificates")
    assert [r["title"] for r in page["items"]] == ["Phòng cháy", "An toàn thông tin", "Đã thu hồi"]
    assert page["counts"] == {"all": 3, "active": 0, "expiring": 1, "expired": 1, "revoked": 1}
    assert [r["id"] for r in teach.get("/certificates", state="REVOKED")["items"]] == [str(revoked)]
    assert teach.get("/certificates", q="khac@")["items"][0]["id"] == str(other)
    assert teach.get("/certificates", q="AAAA-AAAA-aaaa-AAAA")["items"][0]["id"] == str(cert)
    # Anyone's detail and PDF, revoked ones too.
    detail = teach.get(f"/certificates/{revoked}")
    assert detail["revoked"]["reason"] == "Sai"
    assert detail["canManage"] is True
    assert teach.client.get(f"/certificates/{other}/pdf").status_code == 200
