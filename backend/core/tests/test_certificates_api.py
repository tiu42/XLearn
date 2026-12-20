"""UC-13 against PostgreSQL: issuing certificates for a completed course or a passed exam,
and the list of the signed-in learner (GET /me/certificates)."""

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
        verification_code=uuid.uuid4().hex[:16].upper(),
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
                    "SELECT user_id, course_id, exam_id, exam_attempt_id, title, issued_at,"
                    " expires_at, verification_code FROM learning.certificates ORDER BY issued_at"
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

    # Renaming the course later does not change the certificate; finishing again adds none.
    world.execute("UPDATE content.courses SET title = 'Tên mới' WHERE id = :c", c=course)
    finish(world, second)
    assert [c["title"] for c in world.get("/me/certificates")["items"]] == ["Làm việc từ xa"]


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
