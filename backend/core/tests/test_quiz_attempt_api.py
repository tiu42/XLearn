"""UC-08 quiz attempts end to end, against PostgreSQL: intro, start, autosave, submit,
grading, review policies, deadlines."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from course_world import World
from sqlalchemy import text

Q = dict[str, Any]


class QuizWorld:
    """A published course with one quiz lesson the learner is enrolled in."""

    def __init__(self, world: World, **settings: Any) -> None:
        self.w = world
        self.course = world.course("An toàn thông tin")
        [self.other, self.lesson] = world.lessons(self.course, "PUBLISHED", "PUBLISHED")
        world.execute("UPDATE content.lessons SET type = 'QUIZ' WHERE id = :l", l=self.lesson)
        self.enrollment = world.enroll(self.course)
        self._quiz(settings)
        self.topic = world.insert(
            "content.topics", course_id=self.course, name="Phishing", created_by=world.instructor
        )
        self.slots = 0

    def _quiz(self, settings: dict[str, Any]) -> None:
        values = {"lesson_id": self.lesson, "updated_by": self.w.instructor, **settings}
        values.setdefault("shuffle_options", False)
        columns = ", ".join(values)
        params = ", ".join(f":{c}" for c in values)
        self.w.execute(f"INSERT INTO content.quizzes ({columns}) VALUES ({params})", **values)

    def question(
        self,
        qtype: str,
        stem: str,
        *,
        options: list[tuple[str, bool]] | None = None,
        accepted: list[str] | None = None,
        status: str = "APPROVED",
        topic: bool = False,
        explanation: str | None = "Vì thế.",
    ) -> uuid.UUID:
        qid = self.w.insert(
            "bank.questions", course_id=self.course, type=qtype, status=status, source="MANUAL"
        )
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
            explanation=explanation,
        )
        self.w.execute(
            "UPDATE bank.questions SET current_version_id = :v WHERE id = :q", v=version, q=qid
        )
        if topic:
            self.w.execute("INSERT INTO bank.question_topics VALUES (:q, :t)", q=qid, t=self.topic)
        return qid

    def fixed(self, question_id: uuid.UUID, points: float = 1) -> None:
        self.slots += 1
        self.w.insert(
            "content.quiz_slots",
            lesson_id=self.lesson,
            position=self.slots,
            kind="QUESTION",
            question_id=question_id,
            points=points,
        )

    def random(self, points: float = 1) -> None:
        self.slots += 1
        self.w.insert(
            "content.quiz_slots",
            lesson_id=self.lesson,
            position=self.slots,
            kind="RANDOM",
            topic_id=self.topic,
            points=points,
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

    def intro(self) -> Q:
        result: Q = self.w.get(f"/lessons/{self.lesson}/quiz/intro")
        return result

    def start(self, expect: int = 201) -> Q:
        res = self.w.client.post(f"/lessons/{self.lesson}/quiz/attempts")
        assert res.status_code == expect, res.text
        result: Q = res.json()
        return result

    def save(self, attempt: Q, position: int, body: Q, expect: int = 200) -> Q:
        res = self.w.client.put(f"/quiz-attempts/{attempt['id']}/questions/{position}", json=body)
        assert res.status_code == expect, res.text
        result: Q = res.json()
        return result

    def submit(self, attempt: Q) -> Q:
        res = self.w.client.post(f"/quiz-attempts/{attempt['id']}/submit")
        assert res.status_code == 200, res.text
        result: Q = res.json()
        return result

    def answer_all_right(self, attempt: Q) -> None:
        self.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})
        self.save(attempt, 2, {"response": {"selectedKeys": ["C", "A"]}})
        self.save(attempt, 3, {"response": {"selectedKeys": ["B"]}})
        self.save(attempt, 4, {"response": {"textAnswer": "cong nghe thong tin"}})

    def progress(self) -> tuple[str, Any]:
        with self.w.engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT status, quiz_grade FROM learning.lesson_progress"
                    " WHERE lesson_id = :l AND user_id = :u"
                ),
                {"l": self.lesson, "u": self.w.learner},
            ).one()
        return row[0], row[1]


def test_intro_before_any_attempt(world: World) -> None:
    qw = QuizWorld(world, max_attempts=3, time_limit_minutes=20, pass_score=7)
    qw.standard()
    intro = qw.intro()
    assert intro["questionCount"] == 4
    assert intro["totalPoints"] == 10
    assert intro["attemptsLeft"] == 3
    assert intro["passScore"] == 7
    assert intro["gradingMethod"] == "HIGHEST"
    assert (intro["canStart"], intro["cannotStartReason"]) == (True, None)
    assert intro["attempts"] == [] and intro["grade"] is None


def test_quiz_needs_a_quiz_lesson(world: World) -> None:
    qw = QuizWorld(world)
    assert world.client.get(f"/lessons/{qw.other}/quiz/intro").status_code == 404
    assert world.client.post(f"/lessons/{qw.other}/quiz/attempts").status_code == 404
    res = world.client.post(f"/lessons/{qw.lesson}/quiz/attempts")
    assert res.status_code == 422 and res.json()["code"] == "NOT_ENOUGH_QUESTIONS"
    assert qw.intro()["cannotStartReason"] == "NO_QUESTIONS"


def test_attempt_hides_answers_and_resumes(world: World) -> None:
    qw = QuizWorld(world, time_limit_minutes=20)
    qw.standard()
    attempt = qw.start()
    assert attempt["attemptNo"] == 1 and attempt["status"] == "IN_PROGRESS"
    started = datetime.fromisoformat(attempt["startedAt"])
    assert datetime.fromisoformat(attempt["deadlineAt"]) == started + timedelta(minutes=20)
    first = attempt["questions"][0]
    assert first["question"]["options"] == [
        {"key": "A", "text": "Bấm link"},
        {"key": "B", "text": "Báo IT"},
    ]
    assert attempt["questions"][3]["question"]["options"] is None
    assert "is_correct" not in json.dumps(attempt) and "Vì thế" not in json.dumps(attempt)

    again = qw.start(expect=200)
    assert again["id"] == attempt["id"]
    intro = qw.intro()
    assert intro["inProgressAttemptId"] == attempt["id"]
    assert intro["canStart"] is True
    assert qw.progress()[0] == "IN_PROGRESS"


def test_autosave_overwrites_and_flags(world: World) -> None:
    qw = QuizWorld(world)
    qw.standard()
    attempt = qw.start()
    qw.save(attempt, 1, {"response": {"selectedKeys": ["A"]}})
    qw.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})
    qw.save(attempt, 2, {"flagged": True})
    qw.save(attempt, 4, {"response": {"textAnswer": "  "}})
    saved = world.get(f"/quiz-attempts/{attempt['id']}")
    by_pos = {q["position"]: q for q in saved["questions"]}
    assert by_pos[1]["response"] == {"selectedKeys": ["B"], "textAnswer": None}
    assert (by_pos[2]["flagged"], by_pos[2]["response"]) == (True, None)
    assert by_pos[4]["response"] is None
    assert saved["lastSavedAt"] is not None
    qw.save(attempt, 1, {"response": None})
    assert world.get(f"/quiz-attempts/{attempt['id']}")["questions"][0]["response"] is None


def test_autosave_rejects_answers_that_do_not_fit(world: World) -> None:
    qw = QuizWorld(world)
    qw.standard()
    attempt = qw.start()
    qw.save(attempt, 1, {"response": {"selectedKeys": ["A", "B"]}}, expect=400)
    qw.save(attempt, 1, {"response": {"selectedKeys": ["C"]}}, expect=400)
    qw.save(attempt, 1, {"response": {"textAnswer": "B"}}, expect=400)
    qw.save(attempt, 4, {"response": {"selectedKeys": ["A"]}}, expect=400)
    qw.save(attempt, 1, {}, expect=400)
    qw.save(attempt, 9, {"flagged": True}, expect=404)
    other = uuid.uuid4()
    assert world.client.get(f"/quiz-attempts/{other}").status_code == 404


def test_submit_grades_and_completes_the_lesson(world: World) -> None:
    qw = QuizWorld(world, pass_score=7)
    qw.standard()
    attempt = qw.start()
    qw.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})  # 4
    qw.save(attempt, 2, {"response": {"selectedKeys": ["A"]}})  # half of the set: 0
    qw.save(attempt, 3, {"response": {"selectedKeys": ["B"]}})  # 1
    qw.save(attempt, 4, {"response": {"textAnswer": "it"}})  # 2
    result = qw.submit(attempt)
    assert result["attempt"]["score"] == 7 and result["attempt"]["passed"] is True
    assert result["grade"] == 7 and result["passed"] is True
    assert result["lessonCompleted"] is True
    assert result["correctCount"] == 3 and result["questionCount"] == 4
    review = {q["position"]: q for q in result["questions"]}
    assert review[2]["isCorrect"] is False and review[2]["correctKeys"] == ["A", "C"]
    assert review[4]["acceptedAnswers"] == ["Công nghệ thông tin", "IT"]
    assert review[1]["explanation"] == "Vì thế."
    assert qw.progress() == ("COMPLETED", 7)
    # The quiz is one of two required lessons.
    detail = world.get("/course-slugs/khoa-1")
    assert detail["enrollment"]["progressPct"] == 50

    # Submitting again (another tab) returns the same result; saving is refused.
    assert qw.submit(attempt)["attempt"]["score"] == 7
    res = world.client.put(f"/quiz-attempts/{attempt['id']}/questions/1", json={"flagged": True})
    assert res.status_code == 409 and res.json()["code"] == "ATTEMPT_CLOSED"


def test_failing_then_retrying_with_grading_methods(world: World) -> None:
    qw = QuizWorld(world, pass_score=7, max_attempts=2, grading_method="LAST")
    qw.standard()
    first = qw.start()
    qw.answer_all_right(first)
    assert qw.submit(first)["grade"] == 10

    second = qw.start()
    assert second["attemptNo"] == 2 and second["id"] != first["id"]
    result = qw.submit(second)  # nothing answered
    assert result["attempt"]["score"] == 0 and result["grade"] == 0
    # LAST is now 0, but a finished lesson stays finished.
    assert result["passed"] is False and result["lessonCompleted"] is True

    intro = qw.intro()
    assert (intro["canStart"], intro["cannotStartReason"]) == (False, "NO_ATTEMPTS_LEFT")
    assert [a["score"] for a in intro["attempts"]] == [10, 0]
    res = world.client.post(f"/lessons/{qw.lesson}/quiz/attempts")
    assert res.status_code == 409 and res.json()["code"] == "NO_ATTEMPTS_LEFT"


def test_failing_leaves_the_lesson_open(world: World) -> None:
    qw = QuizWorld(world, pass_score=7)
    qw.standard()
    attempt = qw.start()
    qw.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})
    result = qw.submit(attempt)
    assert (result["grade"], result["passed"], result["lessonCompleted"]) == (4, False, False)
    assert qw.progress() == ("IN_PROGRESS", 4)


def test_quiz_window(world: World) -> None:
    now = datetime.now(UTC)
    qw = QuizWorld(world, opens_at=now + timedelta(days=1))
    qw.standard()
    assert qw.intro()["cannotStartReason"] == "NOT_OPEN_YET"
    res = world.client.post(f"/lessons/{qw.lesson}/quiz/attempts")
    assert res.status_code == 422 and res.json()["code"] == "QUIZ_NOT_OPEN"

    world.execute(
        "UPDATE content.quizzes SET opens_at = :o, closes_at = :c WHERE lesson_id = :l",
        o=now - timedelta(days=2),
        c=now - timedelta(days=1),
        l=qw.lesson,
    )
    assert qw.intro()["cannotStartReason"] == "CLOSED"

    # Closing soon caps the deadline of a timed attempt.
    closes = now + timedelta(minutes=5)
    world.execute(
        "UPDATE content.quizzes SET closes_at = :c, time_limit_minutes = 20 WHERE lesson_id = :l",
        c=closes,
        l=qw.lesson,
    )
    attempt = qw.start()
    assert datetime.fromisoformat(attempt["deadlineAt"]) == closes


def test_time_up_submits_with_the_answers_saved_before(world: World) -> None:
    qw = QuizWorld(world, time_limit_minutes=10, pass_score=4)
    qw.standard()
    attempt = qw.start()
    qw.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})
    deadline = datetime.now(UTC) - timedelta(seconds=1)
    world.execute(
        "UPDATE learning.quiz_attempts SET deadline_at = :d WHERE id = :a",
        d=deadline,
        a=attempt["id"],
    )
    res = world.client.put(
        f"/quiz-attempts/{attempt['id']}/questions/3", json={"response": {"selectedKeys": ["B"]}}
    )
    assert res.status_code == 409 and res.json()["code"] == "ATTEMPT_CLOSED"

    [row] = qw.intro()["attempts"]
    assert row["status"] == "SUBMITTED" and row["autoSubmitted"] is True
    assert row["score"] == 4
    assert datetime.fromisoformat(row["submittedAt"]) == deadline
    assert qw.progress() == ("COMPLETED", 4)


def test_time_up_is_noticed_by_the_intro(world: World) -> None:
    qw = QuizWorld(world, time_limit_minutes=10)
    qw.standard()
    attempt = qw.start()
    # The app's clock, not the database's: the two may differ.
    world.execute(
        "UPDATE learning.quiz_attempts SET deadline_at = :d WHERE id = :a",
        d=datetime.now(UTC) - timedelta(minutes=1),
        a=attempt["id"],
    )
    intro = qw.intro()
    assert intro["inProgressAttemptId"] is None
    assert intro["attempts"][0]["autoSubmitted"] is True
    assert world.get(f"/quiz-attempts/{attempt['id']}")["status"] == "SUBMITTED"


def test_random_slots_draw_approved_questions_without_repeats(world: World) -> None:
    qw = QuizWorld(world)
    fixed = qw.question(
        "TRUE_FALSE", "Cố định", options=[("Đúng", True), ("Sai", False)], topic=True
    )
    qw.fixed(fixed)
    pool = {
        qw.question(
            "TRUE_FALSE", f"Ngẫu nhiên {i}", options=[("Đúng", True), ("Sai", False)], topic=True
        )
        for i in range(2)
    }
    qw.question("TRUE_FALSE", "Nháp", options=[("Đúng", True)], status="DRAFT", topic=True)
    qw.random()
    qw.random()
    qw.random()  # only two questions left in the topic

    attempt = qw.start()
    stems = [q["question"]["stem"] for q in attempt["questions"]]
    assert stems[0] == "Cố định"
    assert sorted(stems[1:]) == ["Ngẫu nhiên 0", "Ngẫu nhiên 1"]
    assert len(pool) == 2
    with world.engine.connect() as conn:
        missing, max_score = conn.execute(
            text("SELECT missing_slots, max_score FROM learning.quiz_attempts WHERE id = :a"),
            {"a": attempt["id"]},
        ).one()
    assert (missing, max_score) == (1, 3)


def test_shuffled_options_are_graded_by_what_was_shown(world: World) -> None:
    qw = QuizWorld(world, shuffle_options=True)
    qw.fixed(
        qw.question(
            "SINGLE",
            "Chọn C",
            options=[("A sai", False), ("B sai", False), ("C đúng", True), ("D sai", False)],
        )
    )
    attempt = qw.start()
    options = attempt["questions"][0]["question"]["options"]
    key = next(o["key"] for o in options if o["text"] == "C đúng")
    qw.save(attempt, 1, {"response": {"selectedKeys": [key]}})
    result = qw.submit(attempt)
    assert result["attempt"]["score"] == 1
    assert result["questions"][0]["correctKeys"] == [key]


def test_review_policy_never_shows_only_the_score(world: World) -> None:
    qw = QuizWorld(world, review_policy="NEVER")
    qw.standard()
    attempt = qw.start()
    qw.answer_all_right(attempt)
    result = qw.submit(attempt)
    assert result["attempt"]["score"] == 10
    assert (result["reviewAvailable"], result["questions"], result["correctCount"]) == (
        False,
        None,
        None,
    )
    assert "Báo IT" not in json.dumps(result)


def test_review_after_close(world: World) -> None:
    closes = datetime.now(UTC) + timedelta(days=1)
    qw = QuizWorld(world, review_policy="AFTER_CLOSE", closes_at=closes)
    qw.standard()
    attempt = qw.start()
    result = qw.submit(attempt)
    assert result["reviewAvailable"] is False
    assert datetime.fromisoformat(result["reviewAvailableAt"]) == closes

    world.execute(
        "UPDATE content.quizzes SET closes_at = :c, review_show_answer = false,"
        " review_show_explanation = false WHERE lesson_id = :l",
        c=datetime.now(UTC) - timedelta(minutes=1),
        l=qw.lesson,
    )
    review = world.get(f"/quiz-attempts/{attempt['id']}/review")
    assert review["reviewAvailable"] is True
    first = review["questions"][0]
    assert first["isCorrect"] is False
    assert (first["correctKeys"], first["explanation"]) == (None, None)


def test_review_waits_for_submission(world: World) -> None:
    qw = QuizWorld(world)
    qw.standard()
    attempt = qw.start()
    res = world.client.get(f"/quiz-attempts/{attempt['id']}/review")
    assert res.status_code == 409 and res.json()["code"] == "ATTEMPT_IN_PROGRESS"


def test_outline_counts_quiz_questions(world: World) -> None:
    qw = QuizWorld(world)
    qw.standard()
    lessons = world.get("/course-slugs/khoa-1")["modules"][0]["lessons"]
    assert [lesson["questionCount"] for lesson in lessons] == [None, 4]


def test_quiz_lesson_returns_its_description(world: World) -> None:
    qw = QuizWorld(world)
    body = {"type": "doc", "content": [{"type": "paragraph", "attrs": {"id": "b1"}}]}
    revision = world.insert(
        "content.lesson_revisions",
        lesson_id=qw.lesson,
        revision_no=1,
        body=json.dumps(body),
        created_by=world.instructor,
        published_at=datetime.now(UTC),
    )
    world.execute(
        "UPDATE content.lessons SET published_revision_id = :r WHERE id = :l",
        r=revision,
        l=qw.lesson,
    )
    assert world.get(f"/lessons/{qw.lesson}")["body"] == body
