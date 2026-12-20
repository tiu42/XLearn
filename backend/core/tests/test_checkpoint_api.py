"""UC-05 part B, in-video questions, against PostgreSQL: markers, the question once reached, the
answer kept once, skipping, and quiz answers copied to question_attempts (D-19)."""

from __future__ import annotations

import json
import uuid
from typing import Any

from course_world import World
from sqlalchemy import text
from test_quiz_attempt_api import QuizWorld
from test_video_lesson_api import MINUTE, give_video, video_lesson, watch

from xlearn_shared.ids import uuid7

Q = dict[str, Any]


class VideoWorld:
    """A published course with one 8-minute video lesson the learner is enrolled in."""

    def __init__(self, world: World, **lesson: Any) -> None:
        self.w = world
        self.course = world.course("An toàn thông tin")
        self.lesson = video_lesson(world, self.course, **lesson)
        give_video(world, self.lesson, 8 * MINUTE)
        world.enroll(self.course)

    def question(
        self,
        qtype: str = "SINGLE",
        options: list[tuple[str, bool]] | None = None,
        *,
        status: str = "APPROVED",
        usage: str = "PRACTICE",
        course: uuid.UUID | None = None,
    ) -> uuid.UUID:
        options = options or [("Bấm link", False), ("Báo IT", True), ("Bỏ qua", False)]
        qid = self.w.insert(
            "bank.questions",
            course_id=course or self.course,
            type=qtype,
            status=status,
            usage=usage,
            source="MANUAL",
        )
        version = self.version(qid, 1, options)
        self.w.execute(
            "UPDATE bank.questions SET current_version_id = :v WHERE id = :q", v=version, q=qid
        )
        return qid

    def version(self, qid: uuid.UUID, no: int, options: list[tuple[str, bool]]) -> uuid.UUID:
        return self.w.insert(
            "bank.question_versions",
            question_id=qid,
            version_no=no,
            stem=f"Câu hỏi bản {no}?",
            options=json.dumps(
                [{"id": f"o{i}", "text": t, "is_correct": ok} for i, (t, ok) in enumerate(options)]
            ),
            explanation="Vì thế.",
        )

    def checkpoint(self, at_ms: int, question: uuid.UUID | None = None, **values: Any) -> uuid.UUID:
        return self.w.insert(
            "content.video_checkpoints",
            lesson_id=self.lesson,
            at_ms=at_ms,
            question_id=question or self.question(),
            created_by=self.w.instructor,
            **values,
        )

    def markers(self) -> list[Q]:
        result: list[Q] = self.w.get(f"/lessons/{self.lesson}")["video"]["checkpoints"]
        return result

    def ask(self, checkpoint: uuid.UUID, expect: int = 200) -> Q:
        res = self.w.client.get(f"/video-checkpoints/{checkpoint}/question")
        assert res.status_code == expect, res.text
        result: Q = res.json()
        return result

    def answer(self, checkpoint: uuid.UUID, expect: int = 201, **body: Any) -> Q:
        body.setdefault("attemptId", str(uuid7()))
        res = self.w.client.post(f"/video-checkpoints/{checkpoint}/attempts", json=body)
        assert res.status_code == expect, res.text
        result: Q = res.json()
        return result


def key_of(question: Q, option_text: str) -> str:
    [key] = [o["key"] for o in question["question"]["options"] if o["text"] == option_text]
    return key


def test_markers_in_time_order_without_questions(world: World) -> None:
    vw = VideoWorld(world)
    late = vw.checkpoint(3 * MINUTE, allow_skip=False)
    early = vw.checkpoint(1 * MINUTE)
    assert vw.markers() == [
        {"id": str(early), "atMs": MINUTE, "state": "PENDING", "allowSkip": True},
        {"id": str(late), "atMs": 3 * MINUTE, "state": "PENDING", "allowSkip": False},
    ]


def test_hidden_checkpoints(world: World) -> None:
    """2b: a question no longer APPROVED, for exams only, of an unasked type or of another
    course hides its checkpoint; so does a removed one."""
    vw = VideoWorld(world)
    other = world.course("Khác")
    hidden = [
        vw.checkpoint(10_000, vw.question(status="RETIRED")),
        vw.checkpoint(20_000, vw.question(status="DRAFT")),
        vw.checkpoint(30_000, vw.question(usage="EXAM")),
        vw.checkpoint(40_000, vw.question("FILL")),
        vw.checkpoint(50_000, vw.question(course=other)),
        vw.checkpoint(60_000, status="REMOVED"),
    ]
    shown = vw.checkpoint(70_000, vw.question(usage="BOTH"))
    assert [m["id"] for m in vw.markers()] == [str(shown)]
    watch(world, vw.lesson, (0, 2 * MINUTE))
    for checkpoint in hidden:
        assert vw.ask(checkpoint, 404)["code"] == "NOT_FOUND"
    lessons = world.get("/course-slugs/khoa-1")["modules"][0]["lessons"]
    assert [lesson["questionCount"] for lesson in lessons] == [1]


def test_question_only_once_reached(world: World) -> None:
    """8.5: not before the learner has watched to 3 s before it."""
    vw = VideoWorld(world)
    checkpoint = vw.checkpoint(MINUTE)
    assert vw.ask(checkpoint, 409)["code"] == "CHECKPOINT_NOT_REACHED"
    assert vw.answer(checkpoint, 409, skipped=True)["code"] == "CHECKPOINT_NOT_REACHED"
    watch(world, vw.lesson, (0, MINUTE - 3_001))
    vw.ask(checkpoint, 409)
    watch(world, vw.lesson, (0, MINUTE - 3_000))
    body = vw.ask(checkpoint)
    assert body["checkpointId"] == str(checkpoint) and body["atMs"] == MINUTE
    assert body["allowSkip"] is True and body["previous"] is None
    question = body["question"]
    assert question["type"] == "SINGLE" and question["stem"] == "Câu hỏi bản 1?"
    assert sorted(o["text"] for o in question["options"]) == sorted(
        ["Bấm link", "Báo IT", "Bỏ qua"]
    )
    assert set(question) == {"questionVersionId", "type", "stem", "options"}


def test_seek_forward_or_finished_lesson_skips_the_check(world: World) -> None:
    vw = VideoWorld(world, allow_seek_forward=True)
    vw.ask(vw.checkpoint(5 * MINUTE))

    done = VideoWorld(world)
    checkpoint = done.checkpoint(7 * MINUTE)
    watch(world, done.lesson, (0, 10_000))
    done.ask(checkpoint, 409)
    world.execute(
        "UPDATE learning.lesson_progress SET status = 'COMPLETED' WHERE lesson_id = :l",
        l=done.lesson,
    )
    done.ask(checkpoint)


def test_options_shuffled_the_same_way_each_time(world: World) -> None:
    vw = VideoWorld(world, allow_seek_forward=True)
    options = [(f"Phương án {i}", i == 3) for i in range(6)]
    checkpoints = [vw.checkpoint(n * 20_000, vw.question("SINGLE", options)) for n in range(1, 6)]
    orders = [[o["text"] for o in vw.ask(c)["question"]["options"]] for c in checkpoints]
    assert [[o["text"] for o in vw.ask(c)["question"]["options"]] for c in checkpoints] == orders
    assert [o["key"] for o in vw.ask(checkpoints[0])["question"]["options"]] == list("ABCDEF")
    assert any(order != [t for t, _ in options] for order in orders)

    true_false = vw.checkpoint(
        2 * MINUTE, vw.question("TRUE_FALSE", [("Đúng", True), ("Sai", False)])
    )
    assert [o["text"] for o in vw.ask(true_false)["question"]["options"]] == ["Đúng", "Sai"]


def test_right_answer(world: World) -> None:
    vw = VideoWorld(world)
    checkpoint = vw.checkpoint(MINUTE)
    watch(world, vw.lesson, (0, MINUTE))
    question = vw.ask(checkpoint)
    right = key_of(question, "Báo IT")
    attempt_id = str(uuid7())
    result = vw.answer(checkpoint, attemptId=attempt_id, selectedKeys=[right], responseTimeMs=4200)
    assert result == {
        "attemptId": attempt_id,
        "skipped": False,
        "isCorrect": True,
        "selectedKeys": [right],
        "correctKeys": [right],
        "explanation": "Vì thế.",
    }
    assert vw.markers()[0]["state"] == "ANSWERED"
    assert vw.ask(checkpoint)["previous"] == result

    with world.engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT source, outcome, is_correct, response, response_time_ms, lesson_id"
                " FROM learning.question_attempts WHERE id = :id"
            ),
            {"id": attempt_id},
        ).one()
    assert row[:3] == ("IN_VIDEO", "ANSWERED", True)
    assert row[3] == {"selectedKeys": [right], "optionIds": ["o1"]}
    assert (row[4], row[5]) == (4200, vw.lesson)


def test_wrong_answer_shows_the_right_one(world: World) -> None:
    """5a; without the explanation when the checkpoint hides it."""
    vw = VideoWorld(world)
    checkpoint = vw.checkpoint(MINUTE, show_explanation=False)
    watch(world, vw.lesson, (0, MINUTE))
    question = vw.ask(checkpoint)
    result = vw.answer(checkpoint, selectedKeys=[key_of(question, "Bấm link")])
    assert result["isCorrect"] is False
    assert result["correctKeys"] == [key_of(question, "Báo IT")]
    assert result["explanation"] is None


def test_multi_counts_only_when_exactly_right(world: World) -> None:
    vw = VideoWorld(world, allow_seek_forward=True)
    options = [("Sai tên miền", True), ("Logo đẹp", False), ("Giục gấp", True)]
    first = vw.checkpoint(MINUTE, vw.question("MULTI", options))
    second = vw.checkpoint(2 * MINUTE, vw.question("MULTI", options))
    q1, q2 = vw.ask(first), vw.ask(second)
    partly = vw.answer(first, selectedKeys=[key_of(q1, "Sai tên miền")])
    assert partly["isCorrect"] is False
    keys = [key_of(q2, "Sai tên miền"), key_of(q2, "Giục gấp")]
    assert vw.answer(second, selectedKeys=keys)["isCorrect"] is True


def test_only_the_first_answer_counts(world: World) -> None:
    """Sending again, with the same id or another, gets the first result back (3b, 4a)."""
    vw = VideoWorld(world, allow_seek_forward=True)
    checkpoint = vw.checkpoint(MINUTE)
    question = vw.ask(checkpoint)
    attempt_id = str(uuid7())
    wrong = key_of(question, "Bấm link")
    first = vw.answer(checkpoint, attemptId=attempt_id, selectedKeys=[wrong])
    assert vw.answer(checkpoint, 200, attemptId=attempt_id, selectedKeys=[wrong]) == first
    right = key_of(question, "Báo IT")
    assert vw.answer(checkpoint, 200, selectedKeys=[right]) == first
    assert vw.answer(checkpoint, 200, skipped=True) == first
    with world.engine.connect() as conn:
        count = conn.scalar(text("SELECT count(*) FROM learning.question_attempts"))
    assert count == 1


def test_attempt_id_of_another_answer(world: World) -> None:
    vw = VideoWorld(world, allow_seek_forward=True)
    first, second = vw.checkpoint(MINUTE), vw.checkpoint(2 * MINUTE)
    attempt_id = str(uuid7())
    vw.answer(first, attemptId=attempt_id, skipped=True)
    assert vw.answer(second, 409, attemptId=attempt_id, skipped=True)["code"] == "CONFLICT"


def test_skip(world: World) -> None:
    """Skipping is not wrong and reveals nothing (US-14 AC3)."""
    vw = VideoWorld(world, allow_seek_forward=True)
    checkpoint = vw.checkpoint(MINUTE)
    result = vw.answer(checkpoint, skipped=True)
    assert result | {"attemptId": None} == {
        "attemptId": None,
        "skipped": True,
        "isCorrect": None,
        "selectedKeys": [],
        "correctKeys": [],
        "explanation": None,
    }
    assert vw.markers()[0]["state"] == "SKIPPED"


def test_checkpoint_that_may_not_be_skipped(world: World) -> None:
    vw = VideoWorld(world, allow_seek_forward=True)
    checkpoint = vw.checkpoint(MINUTE, allow_skip=False)
    assert vw.ask(checkpoint)["allowSkip"] is False
    assert vw.answer(checkpoint, 409, skipped=True)["code"] == "CHECKPOINT_NOT_SKIPPABLE"
    question = vw.ask(checkpoint)
    vw.answer(checkpoint, selectedKeys=[key_of(question, "Báo IT")])


def test_answers_that_do_not_fit(world: World) -> None:
    vw = VideoWorld(world, allow_seek_forward=True)
    checkpoint = vw.checkpoint(MINUTE)
    for body in (
        {},
        {"selectedKeys": []},
        {"selectedKeys": ["A", "B"]},
        {"selectedKeys": ["D"]},
        {"selectedKeys": ["Z"]},
        {"selectedKeys": ["A"], "skipped": True},
        {"selectedKeys": ["A"], "textAnswer": "A"},
    ):
        assert vw.answer(checkpoint, 400, **body)["code"] == "VALIDATION_FAILED", body


def test_previous_answer_keeps_the_version_answered(world: World) -> None:
    """An edit after the answer changes neither the question shown nor its result."""
    vw = VideoWorld(world, allow_seek_forward=True)
    qid = vw.question()
    checkpoint = vw.checkpoint(MINUTE, qid)
    question = vw.ask(checkpoint)
    result = vw.answer(checkpoint, selectedKeys=[key_of(question, "Báo IT")])
    newer = vw.version(qid, 2, [("Mới A", True), ("Mới B", False)])
    world.execute("UPDATE bank.questions SET current_version_id = :v WHERE id = :q", v=newer, q=qid)
    again = vw.ask(checkpoint)
    assert again["question"] == question["question"] and again["previous"] == result


def test_not_enrolled(world: World) -> None:
    vw = VideoWorld(world, allow_seek_forward=True)
    checkpoint = vw.checkpoint(MINUTE)
    world.execute("UPDATE learning.enrollments SET status = 'REMOVED'")
    assert vw.ask(checkpoint, 403)["code"] == "ENROLLMENT_REMOVED"
    assert vw.answer(checkpoint, 403, skipped=True)["code"] == "ENROLLMENT_REMOVED"
    assert vw.ask(uuid7(), 404)["code"] == "NOT_FOUND"


def test_submitted_quiz_answers_go_to_question_attempts(world: World) -> None:
    """D-19: one row per question of the submitted attempt, with the options chosen."""
    qw = QuizWorld(world)
    qw.standard()
    attempt = qw.start()
    qw.answer_all_right(attempt)
    qw.save(attempt, 4, {"response": None})
    qw.submit(attempt)
    with world.engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT source, outcome, is_correct, response, quiz_attempt_id::text"
                " FROM learning.question_attempts"
            )
        ).all()
    assert {(r[0], r[1], r[4]) for r in rows} == {("QUIZ", "ANSWERED", attempt["id"])}
    assert sorted((r[2], json.dumps(r[3], sort_keys=True)) for r in rows) == sorted(
        [
            (True, json.dumps({"optionIds": ["o1"], "selectedKeys": ["B"]})),
            (True, json.dumps({"optionIds": ["o0", "o2"], "selectedKeys": ["A", "C"]})),
            (True, json.dumps({"optionIds": ["o1"], "selectedKeys": ["B"]})),
            (False, "null"),
        ]
    )
