"""UC-10 against PostgreSQL: one exam as a candidate sees it (GET /exams/{examId})."""

from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta
from typing import Any

import pytest
from course_world import World
from test_exam_list_api import NOW, assign, exam, hours

from xlearn_core.settings import get_settings

CONFIG_KEY = "c" * 64


@pytest.fixture(autouse=True)
def direct_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hashes over the URL the test client calls, whatever backend/.env says."""
    monkeypatch.setattr(get_settings(), "public_api_url", None)


def attempt(
    world: World,
    exam_id: uuid.UUID,
    no: int,
    status: str = "GRADED",
    score: float | None = None,
) -> uuid.UUID:
    done = status != "IN_PROGRESS"
    return world.insert(
        "exam.exam_attempts",
        exam_id=exam_id,
        user_id=world.learner,
        attempt_no=no,
        status=status,
        started_at=NOW - timedelta(hours=3 - no),
        deadline_at=NOW + timedelta(hours=1),
        submitted_at=NOW - timedelta(hours=2 - no, minutes=30) if done else None,
        score=score,
        max_score=100 if done else None,
        passed=None if score is None else score >= 70,
    )


def detail(world: World, exam_id: uuid.UUID, **headers: str) -> Any:
    res = world.client.get(f"/exams/{exam_id}", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def start(world: World, exam_id: uuid.UUID) -> dict[str, Any]:
    result: dict[str, Any] = detail(world, exam_id)["start"]
    return result


def test_rules_of_the_exam(world: World) -> None:
    course = world.course("An toàn thông tin cơ bản 2026", code="ATTT-26")
    exam_id = exam(
        world,
        "Cuối khóa ATTT",
        -1,
        2,
        course_id=course,
        description="Đọc kỹ quy chế.",
        duration_minutes=45,
        max_attempts=2,
        grading_method="LAST",
        pass_score_pct=70,
    )
    topic = world.insert("content.topics", course_id=course, name="T", created_by=world.instructor)
    for position, points in ((1, 10), (2, 20)):
        question = world.insert(
            "bank.questions",
            course_id=course,
            type="TRUE_FALSE",
            usage="EXAM",
            status="APPROVED",
            source="MANUAL",
        )
        world.execute(
            "INSERT INTO exam.exam_questions (exam_id, question_id, position, points)"
            " VALUES (:e, :q, :p, :pts)",
            e=exam_id,
            q=question,
            p=position,
            pts=points,
        )
    world.insert(
        "exam.exam_rules", exam_id=exam_id, topic_id=topic, question_count=7, points_each=10
    )
    world.insert(
        "exam.exam_overrides",
        exam_id=exam_id,
        user_id=world.learner,
        extra_attempts=1,
        extra_minutes=15,
        reason="Gia hạn",
        granted_by=world.instructor,
    )

    view = detail(world, exam_id)
    assert view == {
        "id": str(exam_id),
        "title": "Cuối khóa ATTT",
        "description": "Đọc kỹ quy chế.",
        "state": "ONGOING",
        "courseCode": "ATTT-26",
        "courseTitle": "An toàn thông tin cơ bản 2026",
        "openAt": view["openAt"],
        "closeAt": view["closeAt"],
        "durationMinutes": 60,
        "questionCount": 9,
        "maxAttempts": 3,
        "attemptsUsed": 0,
        "requireSeb": False,
        "start": {"action": "START", "reason": None},
        "activeAttemptId": None,
        "resultsPublished": False,
        "myAttempts": [],
        "serverNow": view["serverNow"],
    }


def test_standalone_exam(world: World) -> None:
    view = detail(world, exam(world, "Hội nhập", None, None))
    assert (view["courseCode"], view["courseTitle"]) == (None, None)
    assert (view["openAt"], view["closeAt"]) == (None, None)
    assert view["questionCount"] == 0


def test_only_candidates_see_it(world: World) -> None:
    other = world.user("khac@x.internal", "Người Khác")
    for title, values in (
        ("Của người khác", {"to": other}),
        ("Nháp", {"status": "DRAFT"}),
        ("Lưu trữ", {"status": "ARCHIVED"}),
        ("Không gán ai", {"assigned": False}),
    ):
        res = world.client.get(f"/exams/{exam(world, title, **values)}")
        assert res.status_code == 404, title
        assert res.json()["code"] == "NOT_FOUND"
    assert world.client.get(f"/exams/{uuid.uuid4()}").status_code == 404

    by_department = exam(world, "Theo phòng", assigned=False)
    assign(world, by_department, department_id=world.sales)
    assert detail(world, by_department)["title"] == "Theo phòng"


def test_start_and_why_not(world: World) -> None:
    assert start(world, exam(world, "Đang mở")) == {"action": "START", "reason": None}
    assert start(world, exam(world, "Sắp mở", 2, 3)) == {"action": "BLOCKED", "reason": "NOT_OPEN"}
    assert start(world, exam(world, "Chưa lịch", None, None))["reason"] == "NOT_OPEN"
    assert start(world, exam(world, "Đã đóng", -3, -1))["reason"] == "CLOSED"

    used_up = exam(world, "Hết lượt", max_attempts=2)
    attempt(world, used_up, 1)
    attempt(world, used_up, 2)
    assert start(world, used_up) == {"action": "BLOCKED", "reason": "NO_ATTEMPTS_LEFT"}

    # Closed comes first, even with attempts left or one in progress.
    closed = exam(world, "Đóng khi đang làm", -3, -1)
    attempt(world, closed, 1, "IN_PROGRESS")
    assert start(world, closed)["reason"] == "CLOSED"


def test_an_attempt_in_progress_is_resumed(world: World) -> None:
    exam_id = exam(world, "Đang làm dở", max_attempts=2)
    attempt(world, exam_id, 1, "GRADED", 50)
    active = attempt(world, exam_id, 2, "IN_PROGRESS")
    view = detail(world, exam_id)
    assert view["start"] == {"action": "RESUME", "reason": None}
    assert view["activeAttemptId"] == str(active)
    assert view["attemptsUsed"] == 2


def test_extra_attempts_open_the_way_again(world: World) -> None:
    exam_id = exam(world, "Cấp thêm lượt")
    attempt(world, exam_id, 1)
    assert start(world, exam_id)["reason"] == "NO_ATTEMPTS_LEFT"
    world.insert(
        "exam.exam_overrides",
        exam_id=exam_id,
        user_id=world.learner,
        extra_attempts=1,
        reason="Mất điện",
        granted_by=world.instructor,
    )
    assert start(world, exam_id) == {"action": "START", "reason": None}


def test_scores_wait_for_publication(world: World) -> None:
    exam_id = exam(world, "Công bố điểm", max_attempts=3)
    attempt(world, exam_id, 1, "GRADED", 58)
    attempt(world, exam_id, 2, "PENDING_GRADING", 40)
    attempt(world, exam_id, 3, "IN_PROGRESS")

    view = detail(world, exam_id)
    assert view["resultsPublished"] is False
    assert [(a["attemptNo"], a["status"]) for a in view["myAttempts"]] == [
        (1, "GRADED"),
        (2, "PENDING_GRADING"),
        (3, "IN_PROGRESS"),
    ]
    assert all(
        (a["score"], a["maxScore"], a["passed"]) == (None, None, None) for a in view["myAttempts"]
    )

    world.execute("UPDATE exam.exams SET results_published_at = :t", t=hours(1))
    assert detail(world, exam_id)["resultsPublished"] is False  # not yet

    world.execute("UPDATE exam.exams SET results_published_at = :t", t=hours(-1))
    first, pending, active = detail(world, exam_id)["myAttempts"]
    assert (first["score"], first["maxScore"], first["passed"]) == (58, 100, False)
    assert pending["score"] is None  # no final score until graded (UC-12 2a)
    assert active["score"] is None and active["submittedAt"] is None


def seb_exam(world: World, **values: Any) -> uuid.UUID:
    return exam(
        world,
        "Thi SEB",
        require_seb=True,
        seb_config_key=CONFIG_KEY,
        seb_browser_exam_keys=["bek-1", "bek-2"],
        **values,
    )


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_seb_required_without_seb(world: World) -> None:
    exam_id = seb_exam(world)
    res = world.client.get(f"/exams/{exam_id}")
    assert res.status_code == 403
    problem = res.json()
    assert problem["code"] == "SEB_REQUIRED"
    assert problem["examTitle"] == "Thi SEB"
    assert "durationMinutes" not in problem

    wrong = sha(f"https://testserver/exams/{exam_id}" + "khac")
    res = world.client.get(
        f"/exams/{exam_id}",
        headers={"X-SafeExamBrowser-ConfigKeyHash": wrong, "X-SafeExamBrowser-RequestHash": wrong},
    )
    assert res.status_code == 403

    # Somebody else's exam stays a 404: SEB_REQUIRED would tell it exists.
    other = world.user("khac@x.internal", "Người Khác")
    assert world.client.get(f"/exams/{seb_exam(world, to=other)}").status_code == 404


def test_seb_config_key_or_browser_exam_key(world: World) -> None:
    exam_id = seb_exam(world)
    url = f"https://testserver/exams/{exam_id}"
    view = detail(world, exam_id, **{"X-SafeExamBrowser-ConfigKeyHash": sha(url + CONFIG_KEY)})
    assert view["requireSeb"] is True
    detail(world, exam_id, **{"X-SafeExamBrowser-RequestHash": sha(url + "bek-2").upper()})

    # Hashed over another URL: rejected.
    other_url = sha(f"https://testserver/exams/{uuid.uuid4()}" + CONFIG_KEY)
    res = world.client.get(
        f"/exams/{exam_id}", headers={"X-SafeExamBrowser-ConfigKeyHash": other_url}
    )
    assert res.status_code == 403


def test_seb_hash_over_the_public_url(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "public_api_url", "http://localhost:5173/api/v1/")
    exam_id = seb_exam(world)
    public = sha(f"http://localhost:5173/api/v1/exams/{exam_id}" + CONFIG_KEY)
    detail(world, exam_id, **{"X-SafeExamBrowser-ConfigKeyHash": public})
    direct = sha(f"https://testserver/exams/{exam_id}" + CONFIG_KEY)
    res = world.client.get(f"/exams/{exam_id}", headers={"X-SafeExamBrowser-ConfigKeyHash": direct})
    assert res.status_code == 403


def test_seb_exam_without_keys_lets_nobody_in(world: World) -> None:
    exam_id = exam(world, "Chưa có khóa", require_seb=True)
    res = world.client.get(
        f"/exams/{exam_id}",
        headers={"X-SafeExamBrowser-ConfigKeyHash": sha(f"https://testserver/exams/{exam_id}")},
    )
    assert res.status_code == 403
