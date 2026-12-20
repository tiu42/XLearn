"""UC-11 against PostgreSQL: starting an exam attempt, the paper, autosave, submitting,
grading, deadlines, SEB and the exam lock for the AI Gateway."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import redis
from course_world import World
from test_exam_list_api import exam

from xlearn_core.settings import get_settings

Q = dict[str, Any]
CONFIG_KEY = "c" * 64


@pytest.fixture(autouse=True)
def direct_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hashes over the URL the test client calls, whatever backend/.env says."""
    monkeypatch.setattr(get_settings(), "public_api_url", None)


class ExamWorld:
    """An ongoing exam of a course, assigned to the learner, with no question yet."""

    def __init__(self, world: World, **values: Any) -> None:
        self.w = world
        self.course = world.course("An toàn thông tin")
        values.setdefault("shuffle_questions", False)
        values.setdefault("shuffle_options", False)
        self.id = exam(world, "Cuối khóa ATTT", course_id=self.course, **values)
        self.topic = world.insert(
            "content.topics", course_id=self.course, name="Phishing", created_by=world.instructor
        )
        self.positions = 0

    def question(
        self,
        qtype: str,
        stem: str,
        *,
        options: list[tuple[str, bool]] | None = None,
        accepted: list[str] | None = None,
        status: str = "APPROVED",
        usage: str = "EXAM",
        topic: bool = False,
        difficulty: str | None = None,
    ) -> uuid.UUID:
        row: dict[str, Any] = {
            "course_id": self.course,
            "type": qtype,
            "status": status,
            "usage": usage,
            "source": "MANUAL",
        }
        if difficulty:
            row["difficulty"] = difficulty
        qid = self.w.insert("bank.questions", **row)
        version = self.w.insert(
            "bank.question_versions",
            question_id=qid,
            version_no=1,
            stem=stem,
            options=json.dumps(
                [{"id": f"o{i}", "text": t, "is_correct": ok} for i, (t, ok) in enumerate(options)]
            )
            if options
            else None,
            accepted_answers=json.dumps(accepted) if accepted else None,
            explanation="Vì thế.",
        )
        self.w.execute(
            "UPDATE bank.questions SET current_version_id = :v WHERE id = :q", v=version, q=qid
        )
        if topic:
            self.w.execute("INSERT INTO bank.question_topics VALUES (:q, :t)", q=qid, t=self.topic)
        return qid

    def fixed(self, question_id: uuid.UUID, points: float = 1) -> None:
        self.positions += 1
        self.w.execute(
            "INSERT INTO exam.exam_questions (exam_id, question_id, position, points)"
            " VALUES (:e, :q, :p, :pts)",
            e=self.id,
            q=question_id,
            p=self.positions,
            pts=points,
        )

    def rule(self, count: int, points: float = 1, difficulty: str | None = None) -> None:
        self.w.insert(
            "exam.exam_rules",
            exam_id=self.id,
            topic_id=self.topic,
            question_count=count,
            points_each=points,
            difficulty=difficulty,
        )

    def standard(self) -> None:
        """Four questions, 10 points: single 4, multi 3, true/false 1, fill 2."""
        self.fixed(
            self.question("SINGLE", "Nên làm gì?", options=[("Bấm link", False), ("Báo IT", True)]),
            4,
        )
        self.fixed(
            self.question(
                "MULTI",
                "Dấu hiệu lừa đảo?",
                options=[("Sai tên miền", True), ("Logo đẹp", False), ("Giục gấp", True)],
            ),
            3,
        )
        self.fixed(
            self.question(
                "TRUE_FALSE", "Mật khẩu dùng chung được?", options=[("Đúng", False), ("Sai", True)]
            ),
            1,
        )
        self.fixed(
            self.question("FILL", "Báo cho bộ phận nào?", accepted=["Công nghệ thông tin", "IT"]), 2
        )

    def start(self, expect: int = 201, **headers: str) -> Q:
        res = self.w.client.post(f"/exams/{self.id}/attempts", headers=headers)
        assert res.status_code == expect, res.text
        result: Q = res.json()
        return result

    def get(self, attempt: Q, expect: int = 200) -> Q:
        res = self.w.client.get(f"/exam-attempts/{attempt['id']}")
        assert res.status_code == expect, res.text
        result: Q = res.json()
        return result

    def save(self, attempt: Q, position: int, body: Q, expect: int = 200) -> Q:
        res = self.w.client.put(f"/exam-attempts/{attempt['id']}/answers/{position}", json=body)
        assert res.status_code == expect, res.text
        result: Q = res.json()
        return result

    def submit(self, attempt: Q) -> Q:
        res = self.w.client.post(f"/exam-attempts/{attempt['id']}/submit")
        assert res.status_code == 200, res.text
        result: Q = res.json()
        return result

    def row(self, attempt: Q) -> Q:
        with self.w.engine.connect() as conn:
            from sqlalchemy import text

            found = conn.execute(
                text("SELECT * FROM exam.exam_attempts WHERE id = :a"), {"a": attempt["id"]}
            )
            return dict(found.mappings().one())

    def expire(self, attempt: Q, minutes_ago: int = 1) -> None:
        self.w.execute(
            "UPDATE exam.exam_attempts SET deadline_at = now() - make_interval(mins => :m)"
            " WHERE id = :a",
            m=minutes_ago,
            a=attempt["id"],
        )

    def publish(self) -> None:
        self.w.execute(
            "UPDATE exam.exams SET results_published_at = now() - interval '1 minute'"
            " WHERE id = :e",
            e=self.id,
        )


def problem(res: Any, status: int, code: str) -> Q:
    assert res.status_code == status, res.text
    body: Q = res.json()
    assert body["code"] == code
    return body


def lock_ttl(world: World) -> int:
    r = redis.Redis.from_url(os.environ["XL_CORE_REDIS_URL"])
    try:
        return int(r.ttl(f"exam:active:{world.learner}"))
    finally:
        r.close()


# ---------- Starting


def test_start_draws_the_paper(world: World) -> None:
    ew = ExamWorld(world, duration_minutes=45)
    ew.standard()
    before = datetime.now(UTC)
    attempt = ew.start()

    assert attempt["examId"] == str(ew.id)
    assert attempt["examTitle"] == "Cuối khóa ATTT"
    assert attempt["courseTitle"] == "An toàn thông tin"
    assert (attempt["attemptNo"], attempt["status"]) == (1, "IN_PROGRESS")
    assert attempt["requireSeb"] is False
    assert attempt["lastSavedAt"] is None
    deadline = datetime.fromisoformat(attempt["deadlineAt"])
    assert before + timedelta(minutes=45) <= deadline <= datetime.now(UTC) + timedelta(minutes=45)

    questions = attempt["questions"]
    assert [q["position"] for q in questions] == [1, 2, 3, 4]
    assert [q["points"] for q in questions] == [4, 3, 1, 2]
    assert questions[0] == {
        "position": 1,
        "points": 4,
        "question": {
            "type": "SINGLE",
            "stem": "Nên làm gì?",
            "options": [{"key": "A", "text": "Bấm link"}, {"key": "B", "text": "Báo IT"}],
        },
        "response": None,
        "flagged": False,
    }
    assert questions[3]["question"]["options"] is None
    # Nothing in the paper gives an answer away.
    text = json.dumps(attempt)
    assert "isCorrect" not in text and "explanation" not in text and "is_correct" not in text

    row = ew.row(attempt)
    assert row["max_score"] == 10
    assert row["seb_verified"] is False


def test_extra_minutes_and_closing_time_bound_the_deadline(world: World) -> None:
    ew = ExamWorld(world, duration_minutes=30, close_at=datetime.now(UTC) + timedelta(minutes=10))
    ew.standard()
    attempt = ew.start()
    assert datetime.fromisoformat(attempt["deadlineAt"]) <= datetime.now(UTC) + timedelta(
        minutes=10
    )

    other = ExamWorld(world, duration_minutes=30)
    other.standard()
    world.insert(
        "exam.exam_overrides",
        exam_id=other.id,
        user_id=world.learner,
        extra_minutes=15,
        reason="Gia hạn",
        granted_by=world.instructor,
    )
    deadline = datetime.fromisoformat(other.start()["deadlineAt"])
    assert deadline > datetime.now(UTC) + timedelta(minutes=44)


def test_random_rules_draw_distinct_eligible_questions(world: World) -> None:
    ew = ExamWorld(world)
    fixed = ew.question("TRUE_FALSE", "Cố định", options=[("Đúng", True), ("Sai", False)])
    ew.w.execute("INSERT INTO bank.question_topics VALUES (:q, :t)", q=fixed, t=ew.topic)
    ew.fixed(fixed)
    pool = {
        ew.question("TRUE_FALSE", f"Câu {i}", options=[("Đúng", True), ("Sai", False)], topic=True)
        for i in range(3)
    }
    # Never drawn: practice only, a draft, or of another difficulty.
    ew.question("TRUE_FALSE", "Luyện tập", usage="PRACTICE", topic=True)
    ew.question("TRUE_FALSE", "Nháp", status="DRAFT", topic=True)
    ew.rule(3, points=2)
    assert pool

    questions = ew.start()["questions"]
    stems = [q["question"]["stem"] for q in questions]
    assert stems[0] == "Cố định"
    assert sorted(stems[1:]) == ["Câu 0", "Câu 1", "Câu 2"]
    assert [q["points"] for q in questions] == [1, 2, 2, 2]


def test_rule_by_difficulty(world: World) -> None:
    ew = ExamWorld(world)
    ew.question("TRUE_FALSE", "Dễ", options=[("Đúng", True)], topic=True, difficulty="EASY")
    ew.question("TRUE_FALSE", "Khó", options=[("Đúng", True)], topic=True, difficulty="HARD")
    ew.rule(1, difficulty="HARD")
    assert [q["question"]["stem"] for q in ew.start()["questions"]] == ["Khó"]


def test_not_enough_questions_starts_nothing(world: World) -> None:
    empty = ExamWorld(world)
    problem(world.client.post(f"/exams/{empty.id}/attempts"), 422, "NOT_ENOUGH_QUESTIONS")

    short = ExamWorld(world)
    short.question("TRUE_FALSE", "Một câu", options=[("Đúng", True)], topic=True)
    short.rule(2)
    problem(world.client.post(f"/exams/{short.id}/attempts"), 422, "NOT_ENOUGH_QUESTIONS")

    retired = ExamWorld(world)
    retired.fixed(retired.question("TRUE_FALSE", "Cũ", options=[("Đúng", True)], status="RETIRED"))
    problem(world.client.post(f"/exams/{retired.id}/attempts"), 422, "NOT_ENOUGH_QUESTIONS")

    detail = world.get(f"/exams/{short.id}")
    assert detail["attemptsUsed"] == 0


def test_shuffle(world: World) -> None:
    ew = ExamWorld(world, shuffle_questions=True, shuffle_options=True)
    for i in range(12):
        ew.fixed(ew.question("SINGLE", f"Câu {i}", options=[(f"P{j}", j == 0) for j in range(6)]))
    ew.fixed(ew.question("TRUE_FALSE", "Đ/S", options=[("Đúng", True), ("Sai", False)]))
    questions = ew.start()["questions"]
    stems = [q["question"]["stem"] for q in questions]
    assert stems != sorted(stems, key=lambda s: (len(s), s))  # 1 in 13! to fail by chance
    orders = [
        [o["text"] for o in q["question"]["options"]]
        for q in questions
        if q["question"]["type"] == "SINGLE"
    ]
    assert any(order != [f"P{j}" for j in range(6)] for order in orders)
    tf = next(q for q in questions if q["question"]["type"] == "TRUE_FALSE")
    assert [o["text"] for o in tf["question"]["options"]] == ["Đúng", "Sai"]


def test_resume_instead_of_a_second_attempt(world: World) -> None:
    ew = ExamWorld(world, max_attempts=2)
    ew.standard()
    first = ew.start()
    again = ew.start(expect=200)
    assert again["id"] == first["id"]
    assert world.get(f"/exams/{ew.id}")["start"] == {"action": "RESUME", "reason": None}
    assert world.get(f"/exams/{ew.id}")["activeAttemptId"] == first["id"]


def test_why_an_attempt_cannot_start(world: World) -> None:
    upcoming = ExamWorld(
        world,
        open_at=datetime.now(UTC) + timedelta(hours=1),
        close_at=datetime.now(UTC) + timedelta(hours=2),
    )
    upcoming.standard()
    body = problem(world.client.post(f"/exams/{upcoming.id}/attempts"), 422, "EXAM_NOT_OPEN")
    assert body["reason"] == "NOT_OPEN"

    ended = ExamWorld(
        world,
        open_at=datetime.now(UTC) - timedelta(hours=2),
        close_at=datetime.now(UTC) - timedelta(hours=1),
    )
    ended.standard()
    body = problem(world.client.post(f"/exams/{ended.id}/attempts"), 422, "EXAM_NOT_OPEN")
    assert body["reason"] == "CLOSED"

    once = ExamWorld(world, max_attempts=1)
    once.standard()
    once.submit(once.start())
    problem(world.client.post(f"/exams/{once.id}/attempts"), 409, "NO_ATTEMPTS_LEFT")

    other = world.user("khac@x.internal", "Người Khác")
    elsewhere = exam(world, "Của người khác", to=other)
    problem(world.client.post(f"/exams/{elsewhere}/attempts"), 404, "NOT_FOUND")


def test_seb(world: World) -> None:
    ew = ExamWorld(world, require_seb=True, seb_config_key=CONFIG_KEY)
    ew.standard()
    body = problem(world.client.post(f"/exams/{ew.id}/attempts"), 403, "SEB_REQUIRED")
    assert body["examTitle"] == "Cuối khóa ATTT"
    assert world.get("/me/exams")["items"][0]["attemptsUsed"] == 0

    def seb(path: str) -> dict[str, str]:
        digest = hashlib.sha256((f"https://testserver{path}" + CONFIG_KEY).encode()).hexdigest()
        return {"X-SafeExamBrowser-ConfigKeyHash": digest}

    attempt = ew.start(**seb(f"/exams/{ew.id}/attempts"))
    assert attempt["requireSeb"] is True
    assert ew.row(attempt)["seb_verified"] is True

    # Every request of the attempt needs SEB too.
    path = f"/exam-attempts/{attempt['id']}"
    problem(world.client.get(path), 403, "SEB_REQUIRED")
    assert world.client.get(path, headers=seb(path)).status_code == 200
    answer = f"{path}/answers/1"
    problem(world.client.put(answer, json={"flagged": True}), 403, "SEB_REQUIRED")
    res = world.client.put(answer, json={"flagged": True}, headers=seb(answer))
    assert res.status_code == 200, res.text
    problem(world.client.post(f"{path}/submit"), 403, "SEB_REQUIRED")
    res = world.client.post(f"{path}/submit", headers=seb(f"{path}/submit"))
    assert res.status_code == 200, res.text


# ---------- Saving


def test_autosave_and_resume(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    attempt = ew.start()
    saved = ew.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})
    assert saved["position"] == 1
    ew.save(attempt, 2, {"flagged": True})
    ew.save(attempt, 2, {"response": {"selectedKeys": ["C", "A"]}})
    ew.save(attempt, 4, {"response": {"textAnswer": "  IT  "}, "flagged": True})
    ew.save(attempt, 4, {"flagged": False})

    again = ew.get(attempt)
    assert again["lastSavedAt"] is not None
    by_position = {q["position"]: q for q in again["questions"]}
    assert by_position[1]["response"] == {"selectedKeys": ["B"], "textAnswer": None}
    assert (by_position[2]["response"]["selectedKeys"], by_position[2]["flagged"]) == (
        ["A", "C"],
        True,
    )
    assert by_position[4]["response"]["textAnswer"] == "IT"
    assert by_position[4]["flagged"] is False
    assert by_position[3]["response"] is None

    ew.save(attempt, 1, {"response": None})
    assert ew.get(attempt)["questions"][0]["response"] is None


def test_answers_must_fit_the_question(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    attempt = ew.start()
    for position, body in (
        (1, {"response": {"selectedKeys": ["A", "B"]}}),  # two keys, one answer
        (1, {"response": {"selectedKeys": ["C"]}}),  # no option C
        (1, {"response": {"textAnswer": "B"}}),
        (4, {"response": {"selectedKeys": ["A"]}}),
    ):
        problem(
            world.client.put(f"/exam-attempts/{attempt['id']}/answers/{position}", json=body),
            400,
            "VALIDATION_FAILED",
        )
    assert world.client.put(f"/exam-attempts/{attempt['id']}/answers/1", json={}).status_code == 400
    ew.save(attempt, 9, {"flagged": True}, expect=404)

    other = world.user("khac@x.internal", "Người Khác")
    world.execute(
        "UPDATE exam.exam_attempts SET user_id = :u WHERE id = :a", u=other, a=attempt["id"]
    )
    ew.get(attempt, expect=404)


# ---------- Submitting and grading


def test_grading(world: World) -> None:
    ew = ExamWorld(world, pass_score_pct=70)
    ew.standard()
    attempt = ew.start()
    ew.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})  # right: 4
    ew.save(attempt, 2, {"response": {"selectedKeys": ["A"]}})  # half right: 0
    ew.save(attempt, 3, {"response": {"selectedKeys": ["B"]}})  # right: 1
    ew.save(attempt, 4, {"response": {"textAnswer": "cong nghe   THONG tin"}})  # right: 2

    result = ew.submit(attempt)
    # Not published yet: no score (UC-12 2b).
    assert result == {
        "attemptId": attempt["id"],
        "examId": str(ew.id),
        "status": "GRADED",
        "submittedAt": result["submittedAt"],
        "autoSubmitted": False,
        "score": None,
        "maxScore": None,
        "passed": None,
    }
    row = ew.row(attempt)
    assert (row["score"], row["max_score"], row["passed"]) == (7, 10, True)

    with world.engine.connect() as conn:
        from sqlalchemy import text

        answers = conn.execute(
            text(
                "SELECT position, is_correct, auto_score FROM exam.exam_answers"
                " WHERE attempt_id = :a ORDER BY position"
            ),
            {"a": attempt["id"]},
        ).all()
    assert [tuple(a) for a in answers] == [(1, True, 4), (2, False, 0), (3, True, 1), (4, True, 2)]

    # Submitting again is not an error; once published the score shows.
    ew.publish()
    again = ew.submit(attempt)
    assert (again["score"], again["maxScore"], again["passed"]) == (7, 10, True)
    assert ew.get(attempt)["questions"] == []
    ew.save(attempt, 1, {"flagged": True}, expect=409)


def test_unanswered_questions_score_nothing(world: World) -> None:
    ew = ExamWorld(world, pass_score_pct=50)
    ew.standard()
    attempt = ew.start()
    ew.save(attempt, 3, {"flagged": True})
    ew.submit(attempt)
    row = ew.row(attempt)
    assert (row["score"], row["passed"], row["status"]) == (0, False, "GRADED")


def test_short_text_waits_for_the_instructor(world: World) -> None:
    ew = ExamWorld(world)
    ew.fixed(ew.question("SHORT_TEXT", "Quy trình báo sự cố?", accepted=["Báo IT"]), 5)
    ew.fixed(ew.question("TRUE_FALSE", "Đ/S", options=[("Đúng", True), ("Sai", False)]))
    ew.publish()

    matching = ew.start()
    ew.save(matching, 1, {"response": {"textAnswer": "bao it"}})
    assert ew.submit(matching)["status"] == "GRADED"

    world.execute("UPDATE exam.exams SET max_attempts = 3 WHERE id = :e", e=ew.id)
    waiting = ew.start()
    ew.save(waiting, 1, {"response": {"textAnswer": "Gọi cho trưởng phòng rồi báo IT"}})
    ew.save(waiting, 2, {"response": {"selectedKeys": ["A"]}})
    result = ew.submit(waiting)
    assert (result["status"], result["score"], result["passed"]) == ("PENDING_GRADING", None, None)
    assert ew.row(waiting)["score"] is None

    empty = ew.start()  # a blank SHORT_TEXT is simply wrong
    assert ew.submit(empty)["status"] == "GRADED"


# ---------- Time


def test_time_up_submits_on_the_next_request(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    attempt = ew.start()
    ew.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})
    ew.expire(attempt)

    problem(
        world.client.put(
            f"/exam-attempts/{attempt['id']}/answers/3", json={"response": {"selectedKeys": ["B"]}}
        ),
        409,
        "ATTEMPT_CLOSED",
    )
    row = ew.row(attempt)
    assert (row["status"], row["auto_submitted"], row["score"]) == ("GRADED", True, 4)
    assert row["submitted_at"] == row["deadline_at"]


def test_time_up_is_seen_by_the_detail_and_the_attempt(world: World) -> None:
    ew = ExamWorld(world, max_attempts=2)
    ew.standard()
    attempt = ew.start()
    ew.expire(attempt)
    view = world.get(f"/exams/{ew.id}")
    assert view["start"] == {"action": "START", "reason": None}
    assert view["myAttempts"][0]["status"] == "GRADED"

    second = ew.start()
    ew.expire(second)
    assert ew.get(second)["status"] == "GRADED"


def test_closing_the_exam_ends_the_attempt(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    attempt = ew.start()
    world.execute(
        "UPDATE exam.exams SET close_at = now() - interval '1 minute' WHERE id = :e", e=ew.id
    )
    assert ew.get(attempt)["status"] == "GRADED"
    assert ew.row(attempt)["auto_submitted"] is True


# ---------- Exam lock (NFR-AI-08)


def test_exam_lock_follows_attempts_in_progress(world: World) -> None:
    ew = ExamWorld(world, duration_minutes=30)
    ew.standard()
    assert lock_ttl(world) == -2  # no key
    attempt = ew.start()
    assert 29 * 60 < lock_ttl(world) <= 30 * 60

    ew.submit(attempt)
    assert lock_ttl(world) == -2


def test_exam_lock_cleared_when_time_is_up(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    attempt = ew.start()
    assert lock_ttl(world) > 0
    ew.expire(attempt)
    ew.get(attempt)
    assert lock_ttl(world) == -2
