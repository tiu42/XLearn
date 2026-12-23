"""UC-13 and UC-14 against PostgreSQL: issuing certificates for a completed course or a
passed exam, the list of the signed-in learner (GET /me/certificates), one certificate, its
PDF and checking a verification code."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from course_world import World
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_exam_attempt_api import ExamWorld
from test_lesson_reading_api import finish

from xlearn_core.common.certificates import add_months
from xlearn_core.main import app

NOW = datetime.now(UTC)
COUNTS_EMPTY = {"all": 0, "active": 0, "expiring": 0, "expired": 0}


def certificate(
    world: World,
    title: str,
    *,
    issued_days_ago: float = 10,
    expires_in_days: float | None = None,
    user: uuid.UUID | None = None,
    **values: Any,
) -> uuid.UUID:
    """A certificate of a course of its own, issued ``issued_days_ago`` days ago."""
    values.setdefault("course_id", world.course(title))
    return world.insert(
        "learning.certificates",
        user_id=user or world.learner,
        title=title,
        holder_name="Nguyễn Minh Anh",
        verification_code=values.pop("verification_code", uuid.uuid4().hex[:16].upper()),
        issued_at=NOW - timedelta(days=issued_days_ago),
        expires_at=None if expires_in_days is None else NOW + timedelta(days=expires_in_days),
        **values,
    )


def titles(world: World, **params: Any) -> list[str]:
    return [c["title"] for c in world.get("/me/certificates", **params)["items"]]


def issued(world: World) -> list[Any]:
    with world.engine.connect() as conn:
        return list(
            conn.execute(
                text(
                    "SELECT user_id, course_id, exam_id, exam_attempt_id, title, holder_name,"
                    " issued_at, expires_at, verification_code"
                    " FROM learning.certificates ORDER BY issued_at"
                )
            )
        )


# ---------- The list


def test_needs_login(db: Engine) -> None:
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get("/me/certificates").status_code == 401


def test_empty(world: World) -> None:
    page = world.get("/me/certificates")
    assert (page["items"], page["totalCount"], page["counts"]) == ([], 0, COUNTS_EMPTY)


def test_row(world: World) -> None:
    course_cert = certificate(world, "Kỹ năng đàm phán", issued_days_ago=1, expires_in_days=200)
    ew = ExamWorld(world)
    attempt = world.insert(
        "exam.exam_attempts",
        exam_id=ew.id,
        user_id=world.learner,
        attempt_no=1,
        status="GRADED",
        deadline_at=NOW,
        submitted_at=NOW,
    )
    exam_cert = certificate(
        world,
        "Cuối khóa ATTT",
        issued_days_ago=2,
        course_id=None,
        exam_id=ew.id,
        exam_attempt_id=attempt,
    )
    items = world.get("/me/certificates")["items"]
    assert items[0] == {
        "id": str(course_cert),
        "source": "COURSE",
        "title": "Kỹ năng đàm phán",
        "courseId": items[0]["courseId"],
        "examId": None,
        "issuedAt": items[0]["issuedAt"],
        "expiresAt": items[0]["expiresAt"],
        "state": "ACTIVE",
    }
    assert items[0]["courseId"] is not None and items[0]["expiresAt"] is not None
    assert (items[1]["id"], items[1]["source"]) == (str(exam_cert), "EXAM")
    assert (items[1]["courseId"], items[1]["examId"]) == (None, str(ew.id))


def test_only_valid_certificates_of_the_learner_newest_first(world: World) -> None:
    certificate(world, "Cũ", issued_days_ago=30)
    certificate(world, "Mới", issued_days_ago=1)
    certificate(world, "Giữa", issued_days_ago=10)
    certificate(world, "Thu hồi", status="REVOKED", revoked_at=NOW, revoked_by=world.instructor)
    certificate(world, "Của người khác", user=world.user("khac@x.internal", "Người Khác"))
    assert titles(world) == ["Mới", "Giữa", "Cũ"]


def test_state_follows_the_expiry_date(world: World) -> None:
    certificate(world, "Vô thời hạn", issued_days_ago=1)
    certificate(world, "Còn lâu", issued_days_ago=2, expires_in_days=31)
    certificate(world, "Sắp hết", issued_days_ago=3, expires_in_days=29)
    certificate(world, "Hết hôm qua", issued_days_ago=4, expires_in_days=-1)
    certificate(world, "Hết lâu rồi", issued_days_ago=400, expires_in_days=-35)

    page = world.get("/me/certificates")
    assert [(c["title"], c["state"]) for c in page["items"]] == [
        ("Vô thời hạn", "ACTIVE"),
        ("Còn lâu", "ACTIVE"),
        ("Sắp hết", "EXPIRING"),
        ("Hết hôm qua", "EXPIRED"),
        ("Hết lâu rồi", "EXPIRED"),
    ]
    assert page["counts"] == {"all": 5, "active": 2, "expiring": 1, "expired": 2}

    expired = world.get("/me/certificates", state="EXPIRED")
    assert [c["title"] for c in expired["items"]] == ["Hết hôm qua", "Hết lâu rồi"]
    # The counts stay those of every state, for the tabs.
    assert (expired["totalCount"], expired["counts"]["all"]) == (2, 5)


def test_search_ignores_accents_and_keeps_the_counts_in_step(world: World) -> None:
    certificate(world, "An toàn thông tin cơ bản", expires_in_days=-1)
    certificate(world, "Kỹ năng đàm phán")
    page = world.get("/me/certificates", q="an toan")
    assert [c["title"] for c in page["items"]] == ["An toàn thông tin cơ bản"]
    assert page["counts"] == {"all": 1, "active": 0, "expiring": 0, "expired": 1}
    assert titles(world, q="dam phan", state="EXPIRED") == []


def test_pages(world: World) -> None:
    for i in range(5):
        certificate(world, f"C{i}", issued_days_ago=i)
    # Two issued at the same time: the cursor breaks the tie by id.
    same = NOW - timedelta(days=10)
    for name in ("D1", "D2"):
        certificate(world, name, issued_days_ago=10)
    world.execute("UPDATE learning.certificates SET issued_at = :t WHERE title LIKE 'D%'", t=same)

    seen: list[str] = []
    cursor = None
    while True:
        params: dict[str, Any] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = world.get("/me/certificates", **params)
        seen += [c["title"] for c in page["items"]]
        assert page["totalCount"] == 7
        cursor = page["page"]["nextCursor"]
        assert page["page"]["hasMore"] is (cursor is not None)
        if not cursor:
            break
    assert seen[:5] == ["C0", "C1", "C2", "C3", "C4"]
    assert sorted(seen[5:]) == ["D1", "D2"]


def test_bad_parameters(world: World) -> None:
    for params in ({"state": "VALID"}, {"cursor": "xyz"}, {"limit": 0}, {"q": "x" * 101}):
        assert world.client.get("/me/certificates", params=params).status_code == 400, params


# ---------- Issuing for a course


def test_completing_a_course_issues_its_certificate(world: World) -> None:
    course = world.course("Làm việc từ xa", issues_certificate=True, certificate_validity_months=12)
    first, second = world.lessons(course, "PUBLISHED", "PUBLISHED")
    world.enroll(course)

    finish(world, first)
    assert issued(world) == []
    finish(world, second)
    [cert] = issued(world)
    assert (cert.user_id, cert.course_id, cert.exam_id, cert.title) == (
        world.learner,
        course,
        None,
        "Làm việc từ xa",
    )
    assert cert.expires_at == add_months(cert.issued_at, 12)
    assert len(cert.verification_code) == 16 and cert.verification_code.isalnum()
    assert cert.holder_name == "Nguyễn Minh Anh"

    # Renaming the course or the learner later does not change the certificate; finishing
    # again adds none.
    world.execute("UPDATE content.courses SET title = 'Tên mới' WHERE id = :c", c=course)
    world.execute("UPDATE core.users SET full_name = 'Tên khác' WHERE id = :u", u=world.learner)
    finish(world, second)
    [mine] = world.get("/me/certificates")["items"]
    assert mine["title"] == "Làm việc từ xa"
    assert world.get(f"/certificates/{mine['id']}")["holderName"] == "Nguyễn Minh Anh"


def test_no_certificate_unless_the_course_grants_one(world: World) -> None:
    course = world.course("Không cấp")
    [lesson] = world.lessons(course, "PUBLISHED")
    world.enroll(course)
    finish(world, lesson)
    assert issued(world) == []


def test_a_certificate_without_validity_never_expires(world: World) -> None:
    course = world.course("Vô thời hạn", issues_certificate=True)
    [lesson] = world.lessons(course, "PUBLISHED")
    world.enroll(course)
    finish(world, lesson)
    [cert] = issued(world)
    assert cert.expires_at is None


# ---------- Issuing for an exam


def passing_attempt(ew: ExamWorld) -> dict[str, Any]:
    attempt = ew.start()
    for position, keys in ((1, ["B"]), (2, ["A", "C"]), (3, ["B"])):
        ew.save(attempt, position, {"response": {"selectedKeys": keys}})
    ew.save(attempt, 4, {"response": {"textAnswer": "IT"}})
    return attempt


def test_passing_an_exam_with_published_results_issues_its_certificate(world: World) -> None:
    ew = ExamWorld(world, issues_certificate=True, certificate_validity_months=24, max_attempts=2)
    ew.standard()
    ew.publish()
    attempt = passing_attempt(ew)
    result = ew.submit(attempt)
    [cert] = issued(world)
    assert (cert.exam_id, cert.exam_attempt_id, cert.course_id, cert.title) == (
        ew.id,
        uuid.UUID(attempt["id"]),
        None,
        "Cuối khóa ATTT",
    )
    assert cert.issued_at == datetime.fromisoformat(result["submittedAt"])
    assert cert.expires_at == add_months(cert.issued_at, 24)

    # Passing it again gives no second certificate.
    ew.submit(passing_attempt(ew))
    assert len(issued(world)) == 1


@pytest.mark.parametrize("case", ["not published", "failed", "no certificate"])
def test_no_exam_certificate(world: World, case: str) -> None:
    ew = ExamWorld(world, issues_certificate=case != "no certificate")
    ew.standard()
    if case != "not published":
        ew.publish()
    attempt = passing_attempt(ew) if case != "failed" else ew.start()
    ew.submit(attempt)
    assert issued(world) == []


# ---------- Rules


def test_add_months_keeps_the_day_or_takes_the_last_one() -> None:
    at = datetime(2026, 1, 31, 9, 30, tzinfo=UTC)
    assert add_months(at, 1) == datetime(2026, 2, 28, 9, 30, tzinfo=UTC)
    assert add_months(at, 13) == datetime(2027, 2, 28, 9, 30, tzinfo=UTC)
    assert add_months(datetime(2027, 1, 31, tzinfo=UTC), 13) == datetime(2028, 2, 29, tzinfo=UTC)
    assert add_months(datetime(2026, 12, 21, tzinfo=UTC), 12) == datetime(2027, 12, 21, tzinfo=UTC)


# ---------- One certificate (UC-14)


def exam_certificate(
    world: World, *, published: bool = True
) -> tuple[ExamWorld, uuid.UUID, uuid.UUID]:
    ew = ExamWorld(world)
    if published:
        world.execute(
            "UPDATE exam.exams SET results_published_at = :t WHERE id = :e",
            t=NOW - timedelta(days=1),
            e=ew.id,
        )
    attempt = world.insert(
        "exam.exam_attempts",
        exam_id=ew.id,
        user_id=world.learner,
        attempt_no=1,
        status="GRADED",
        deadline_at=NOW,
        submitted_at=NOW - timedelta(days=2),
        score=9,
        max_score=10,
        passed=True,
    )
    cert = certificate(
        world, "Cuối khóa ATTT", course_id=None, exam_id=ew.id, exam_attempt_id=attempt
    )
    return ew, attempt, cert


def test_detail_of_a_course_certificate(world: World) -> None:
    course = world.course("Kỹ năng đàm phán", slug="ky-nang-dam-phan")
    world.enroll(course, progress_pct=100, status="COMPLETED", completed_at=NOW)
    cert = certificate(
        world,
        "Kỹ năng đàm phán",
        course_id=course,
        expires_in_days=20,
        verification_code="ABCDEFGHJKLMNPQR",
    )
    detail = world.get(f"/certificates/{cert}")
    assert detail == {
        "id": str(cert),
        "source": "COURSE",
        "title": "Kỹ năng đàm phán",
        "holderName": "Nguyễn Minh Anh",
        "verificationCode": "ABCDEFGHJKLMNPQR",
        "issuedAt": detail["issuedAt"],
        "expiresAt": detail["expiresAt"],
        "state": "EXPIRING",
        "course": {
            "id": str(course),
            "slug": "ky-nang-dam-phan",
            "title": "Kỹ năng đàm phán",
            "progressPct": 100.0,
        },
        "exam": None,
        # No company-wide layout saved yet (UC-22 step 6).
        "layout": {
            "companyName": None,
            "signerName": None,
            "signerTitle": None,
            "logoUrl": None,
            "signatureUrl": None,
        },
        "revoked": None,
        "canManage": False,
    }


def test_course_left_without_enrollment_has_no_progress(world: World) -> None:
    cert = certificate(world, "Đã gỡ")
    assert world.get(f"/certificates/{cert}")["course"]["progressPct"] is None


def test_detail_of_an_exam_certificate(world: World) -> None:
    ew, attempt, cert = exam_certificate(world)
    detail = world.get(f"/certificates/{cert}")
    assert (detail["source"], detail["course"], detail["state"]) == ("EXAM", None, "ACTIVE")
    exam = detail["exam"]
    assert (exam["id"], exam["attemptId"], exam["score"], exam["maxScore"]) == (
        str(ew.id),
        str(attempt),
        9.0,
        10.0,
    )
    assert exam["submittedAt"] is not None


def test_exam_score_hidden_unless_published(world: World) -> None:
    _, _, cert = exam_certificate(world, published=False)
    exam = world.get(f"/certificates/{cert}")["exam"]
    assert (exam["score"], exam["maxScore"]) == (None, None)


def test_only_the_holder_sees_a_valid_certificate(world: World) -> None:
    other = certificate(world, "Của người khác", user=world.user("khac@x.internal", "Người Khác"))
    revoked = certificate(
        world, "Thu hồi", status="REVOKED", revoked_at=NOW, revoked_by=world.instructor
    )
    for cert in (other, revoked, uuid.uuid4()):
        for path in (f"/certificates/{cert}", f"/certificates/{cert}/pdf"):
            res = world.client.get(path)
            assert (res.status_code, res.json()["code"]) == (404, "NOT_FOUND"), path
    assert world.client.get("/certificates/not-a-uuid").status_code == 400


def test_detail_needs_login(db: Engine) -> None:
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get(f"/certificates/{uuid.uuid4()}").status_code == 401
        assert client.get(f"/certificates/{uuid.uuid4()}/pdf").status_code == 401
        assert client.get("/certificate-verifications/ABCDEFGHJKLMNPQR").status_code == 401


# ---------- PDF


@pytest.mark.parametrize("expires_in_days", [None, -3])
def test_pdf_also_once_expired(world: World, expires_in_days: float | None) -> None:
    cert = certificate(world, "An toàn thông tin cơ bản", expires_in_days=expires_in_days)
    res = world.client.get(f"/certificates/{cert}/pdf")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-")
    assert res.headers["content-disposition"] == (
        'attachment; filename="chung-chi-an-toan-thong-tin-co-ban.pdf"; '
        "filename*=UTF-8''chung-chi-an-toan-thong-tin-co-ban.pdf"
    )


def test_pdf_of_an_exam_certificate(world: World) -> None:
    _, _, cert = exam_certificate(world)
    res = world.client.get(f"/certificates/{cert}/pdf")
    assert res.status_code == 200 and res.content.startswith(b"%PDF-")


def test_pdf_file_name() -> None:
    from xlearn_core.modules.learning.certificate_pdf import file_name, grouped_code

    assert (
        file_name("Đào tạo: Kỹ năng đàm phán (2026)")
        == "chung-chi-dao-tao-ky-nang-dam-phan-2026.pdf"
    )
    assert file_name("日本語") == "chung-chi.pdf"
    assert grouped_code("ABCDEFGHJKLMNPQR") == "ABCD-EFGH-JKLM-NPQR"


# ---------- Verification (UC-14 3a)


def test_any_employee_checks_a_code(world: World) -> None:
    other = world.user("khac@x.internal", "Người Khác")
    certificate(world, "Kỹ năng đàm phán", user=other, verification_code="ABCDEFGHJKLMNPQR")
    found = world.get("/certificate-verifications/ABCDEFGHJKLMNPQR")
    assert found == {
        "result": "VALID",
        "holderName": "Nguyễn Minh Anh",
        "source": "COURSE",
        "title": "Kỹ năng đàm phán",
        "issuedAt": found["issuedAt"],
        "expiresAt": None,
    }


@pytest.mark.parametrize(
    ("values", "result"),
    [
        ({"expires_in_days": 5}, "VALID"),
        ({"expires_in_days": -1}, "EXPIRED"),
        ({"status": "REVOKED", "revoked_at": NOW}, "REVOKED"),
    ],
)
def test_verification_result(world: World, values: dict[str, Any], result: str) -> None:
    if "revoked_at" in values:
        values["revoked_by"] = world.instructor
    certificate(world, "Mã", verification_code="ZZZZ0000ZZZZ0000", **values)
    assert world.get("/certificate-verifications/ZZZZ0000ZZZZ0000")["result"] == result


def test_unknown_or_malformed_code(world: World) -> None:
    res = world.client.get("/certificate-verifications/ABCDEFGHJKLMNPQR")
    assert (res.status_code, res.json()["code"]) == (404, "NOT_FOUND")
    for code in ("abcdefghjklmnpqr", "ABCD-EFGH-JKLM-NPQR", "SHORT"):
        assert world.client.get(f"/certificate-verifications/{code}").status_code == 400, code
