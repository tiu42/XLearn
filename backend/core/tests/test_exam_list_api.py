"""UC-09 against PostgreSQL: the exams of the signed-in learner (GET /me/exams)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from course_world import World
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine

from xlearn_core.main import app

NOW = datetime.now(UTC)


def hours(n: float | None) -> datetime | None:
    return None if n is None else NOW + timedelta(hours=n)


def exam(
    world: World,
    title: str,
    open_in: float | None = -1,
    close_in: float | None = 1,
    *,
    to: uuid.UUID | None = None,
    assigned: bool = True,
    **values: Any,
) -> uuid.UUID:
    """Published, open from ``open_in`` to ``close_in`` hours from now, and assigned to the
    learner, or to the user ``to``; with ``assigned=False`` to nobody yet."""
    row: dict[str, Any] = {
        "title": title,
        "status": "PUBLISHED",
        "open_at": hours(open_in),
        "close_at": hours(close_in),
        "duration_minutes": 30,
        "pass_score_pct": 70,
        "created_by": world.instructor,
        "published_at": NOW - timedelta(days=1),
        **values,
    }
    if row["status"] == "DRAFT":
        row["published_at"] = None
    exam_id = world.insert("exam.exams", **row)
    if not row.get("course_id"):
        # Its creator owns an exam without a course (22/12/2026).
        world.execute(
            "INSERT INTO exam.exam_instructors (exam_id, user_id, is_owner, assigned_by) "
            "VALUES (:e, :u, true, :u)",
            e=exam_id,
            u=row["created_by"],
        )
    if assigned:
        world.insert("exam.exam_assignees", exam_id=exam_id, user_id=to or world.learner)
    return exam_id


def assign(world: World, exam_id: uuid.UUID, **target: uuid.UUID) -> None:
    world.insert("exam.exam_assignees", exam_id=exam_id, **target)


def attempt(world: World, exam_id: uuid.UUID, no: int, status: str = "GRADED") -> None:
    done = status != "IN_PROGRESS"
    world.insert(
        "exam.exam_attempts",
        exam_id=exam_id,
        user_id=world.learner,
        attempt_no=no,
        status=status,
        started_at=NOW - timedelta(hours=2),
        deadline_at=NOW - timedelta(hours=1),
        submitted_at=NOW - timedelta(hours=1, minutes=30) if done else None,
    )


def titles(world: World, **params: Any) -> list[str]:
    return [e["title"] for e in world.get("/me/exams", **params)["items"]]


def test_needs_login(db: Engine) -> None:
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get("/me/exams").status_code == 401


def test_empty(world: World) -> None:
    page = world.get("/me/exams")
    assert page["items"] == []
    assert page["totalCount"] == 0
    assert page["counts"] == {"all": 0, "upcoming": 0, "ongoing": 0, "ended": 0}


def test_only_published_exams_of_the_learner(world: World) -> None:
    exam(world, "Của tôi")
    exam(world, "Nháp", status="DRAFT")
    exam(world, "Lưu trữ", status="ARCHIVED")
    other = world.user("khac@x.internal", "Người Khác")
    exam(world, "Của người khác", to=other)
    exam(world, "Không gán ai", assigned=False)
    assert titles(world) == ["Của tôi"]


def test_department_targets_include_departments_below(world: World) -> None:
    # The learner is in sales_hn, below sales.
    for title, department in (
        ("Khối cha", world.sales),
        ("Phòng mình", world.sales_hn),
        ("Phòng khác", world.it),
    ):
        assign(world, exam(world, title, assigned=False), department_id=department)
    assert sorted(titles(world)) == ["Khối cha", "Phòng mình"]

    # A department above does not get what is meant for the one below it.
    world.execute("UPDATE core.users SET department_id = :d", d=world.sales)
    assert titles(world) == ["Khối cha"]


def test_course_targets_active_and_completed_enrollments(world: World) -> None:
    for title, status in (("Đang học", "ACTIVE"), ("Đã xong", "COMPLETED"), ("Bị gỡ", "REMOVED")):
        course = world.course(title)
        world.enroll(course, status=status)
        assign(world, exam(world, f"Thi {title}", assigned=False), course_id=course)
    assign(world, exam(world, "Thi khóa chưa học", assigned=False), course_id=world.course("Khác"))
    assert sorted(titles(world)) == ["Thi Đang học", "Thi Đã xong"]


def test_an_exam_taken_stays_after_removal_from_the_course(world: World) -> None:
    course = world.course("Khóa")
    enrollment = world.enroll(course)
    exam_id = exam(world, "Đã làm", assigned=False)
    assign(world, exam_id, course_id=course)
    attempt(world, exam_id, 1)
    world.execute("UPDATE learning.enrollments SET status = 'REMOVED' WHERE id = :e", e=enrollment)
    assert titles(world) == ["Đã làm"]


def test_state_follows_open_and_close_times_only(world: World) -> None:
    exam(world, "Chưa có lịch", None, None)
    exam(world, "Sắp mở", 2, 3)
    exam(world, "Đang mở", -1, 1)
    exam(world, "Mở tới khi đóng tay", -1, None)
    exam(world, "Chưa có lịch, hạn đóng sau", None, 5)
    exam(world, "Đã đóng", -3, -1)
    used_up = exam(world, "Hết lượt mà chưa đóng", -1, 2)
    attempt(world, used_up, 1)

    rows = {e["title"]: e["state"] for e in world.get("/me/exams")["items"]}
    assert rows == {
        "Chưa có lịch": "UPCOMING",
        "Sắp mở": "UPCOMING",
        "Đang mở": "ONGOING",
        "Mở tới khi đóng tay": "ONGOING",
        "Chưa có lịch, hạn đóng sau": "UPCOMING",
        "Đã đóng": "ENDED",
        "Hết lượt mà chưa đóng": "ONGOING",  # attempts do not change the state
    }
    page = world.get("/me/exams", state="UPCOMING")
    assert page["counts"] == {"all": 7, "upcoming": 3, "ongoing": 3, "ended": 1}
    assert page["totalCount"] == 3


def test_order_ongoing_then_upcoming_then_ended(world: World) -> None:
    exam(world, "Đóng sau", -5, 10)
    exam(world, "Đóng trước", -5, 2)
    exam(world, "Không giờ đóng, mở gần đây", -1, None)
    exam(world, "Không giờ đóng, mở lâu rồi", -9, None)
    exam(world, "Mở trước", 3, 4)
    exam(world, "Mở sau", 30, 31)
    exam(world, "Chưa có lịch", None, None)
    exam(world, "Đóng lâu rồi", -50, -40)
    exam(world, "Vừa đóng", -5, -1)
    expected = [
        "Đóng trước",
        "Đóng sau",
        "Không giờ đóng, mở gần đây",
        "Không giờ đóng, mở lâu rồi",
        "Mở trước",
        "Mở sau",
        "Chưa có lịch",
        "Vừa đóng",
        "Đóng lâu rồi",
    ]
    assert titles(world) == expected

    # Page by page, crossing ranks sorted both ways, gives the same order.
    seen: list[str] = []
    cursor = None
    while True:
        page = world.get("/me/exams", limit=2, **({"cursor": cursor} if cursor else {}))
        seen += [e["title"] for e in page["items"]]
        assert page["totalCount"] == 9
        cursor = page["page"]["nextCursor"]
        if not page["page"]["hasMore"]:
            assert cursor is None
            break
    assert seen == expected


def test_row(world: World) -> None:
    course = world.course("Bảo mật", code="BMTT-101")
    exam_id = exam(world, "Cuối khóa", -1, 2, course_id=course, duration_minutes=45, max_attempts=2)
    standalone = exam(world, "Độc lập", -1, 3)
    topic = world.insert("content.topics", course_id=course, name="T", created_by=world.instructor)
    for position in (1, 2, 3):
        question = world.insert(
            "bank.questions",
            course_id=course,
            type="TRUE_FALSE",
            usage="EXAM",
            status="APPROVED",
            source="MANUAL",
        )
        world.execute(
            "INSERT INTO exam.exam_questions (exam_id, question_id, position) VALUES (:e, :q, :p)",
            e=exam_id,
            q=question,
            p=position,
        )
    world.insert("exam.exam_rules", exam_id=exam_id, topic_id=topic, question_count=5)
    world.insert("exam.exam_rules", exam_id=exam_id, topic_id=topic, question_count=2)
    attempt(world, exam_id, 1)
    world.insert(
        "exam.exam_overrides",
        exam_id=exam_id,
        user_id=world.learner,
        extra_attempts=1,
        extra_minutes=15,
        reason="Gia hạn",
        granted_by=world.instructor,
    )

    rows = {e["title"]: e for e in world.get("/me/exams")["items"]}
    row = rows["Cuối khóa"]
    assert row == {
        "id": str(exam_id),
        "title": "Cuối khóa",
        "courseCode": "BMTT-101",
        "state": "ONGOING",
        "openAt": row["openAt"],
        "closeAt": row["closeAt"],
        "durationMinutes": 60,
        "questionCount": 10,
        "maxAttempts": 3,
        "attemptsUsed": 1,
    }
    assert datetime.fromisoformat(row["closeAt"]) == hours(2)
    assert rows["Độc lập"]["courseCode"] is None
    assert rows["Độc lập"]["questionCount"] == 0
    assert rows["Độc lập"]["attemptsUsed"] == 0
    assert rows["Độc lập"]["id"] == str(standalone)


def test_override_of_another_learner_does_not_count(world: World) -> None:
    exam_id = exam(world, "Thi")
    other = world.user("khac@x.internal", "Người Khác")
    world.insert(
        "exam.exam_overrides",
        exam_id=exam_id,
        user_id=other,
        extra_attempts=4,
        reason="Gia hạn",
        granted_by=world.instructor,
    )
    assert world.get("/me/exams")["items"][0]["maxAttempts"] == 1


def test_assigned_twice_is_listed_once(world: World) -> None:
    exam_id = exam(world, "Hai đường")
    assign(world, exam_id, department_id=world.sales_hn)
    assert titles(world) == ["Hai đường"]
    assert world.get("/me/exams")["counts"]["all"] == 1


def test_search_ignores_accents_in_title_course_and_code(world: World) -> None:
    course = world.course("Kỹ năng đàm phán", code="DPKH-201")
    exam(world, "Kiểm tra cuối khóa", course_id=course)
    exam(world, "Sát hạch an toàn")
    assert titles(world, q="sat hach") == ["Sát hạch an toàn"]
    assert titles(world, q="dam phan") == ["Kiểm tra cuối khóa"]
    assert titles(world, q="dpkh") == ["Kiểm tra cuối khóa"]
    page = world.get("/me/exams", q="kiem tra")
    assert page["counts"]["all"] == 1
    assert titles(world, q="100%_") == []


def test_bad_state_and_cursor(world: World) -> None:
    assert world.client.get("/me/exams", params={"state": "CLOSED"}).status_code == 400
    assert world.client.get("/me/exams", params={"cursor": "rac"}).status_code == 400
