"""UC-12 against PostgreSQL: the result of an exam attempt and its review, as for quizzes, with
the score held back until the instructor publishes the results."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from course_world import World
from test_exam_attempt_api import ExamWorld, Q, problem

from xlearn_core.settings import get_settings


@pytest.fixture(autouse=True)
def direct_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "public_api_url", None)


def review(ew: ExamWorld, attempt: Q, expect: int = 200) -> Q:
    res = ew.w.client.get(f"/exam-attempts/{attempt['id']}/review")
    assert res.status_code == expect, res.text
    result: Q = res.json()
    return result


def answered(ew: ExamWorld, *, right: bool = True) -> Q:
    """An attempt at the standard paper, submitted: 7/10 with ``right``, else 0/10."""
    attempt = ew.start()
    if right:
        ew.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})  # 4
        ew.save(attempt, 2, {"response": {"selectedKeys": ["A"]}})  # half right: 0
        ew.save(attempt, 3, {"response": {"selectedKeys": ["B"]}})  # 1
        ew.save(attempt, 4, {"response": {"textAnswer": "IT"}})  # 2
    else:
        ew.save(attempt, 1, {"response": {"selectedKeys": ["A"]}})
    ew.submit(attempt)
    return attempt


def allow(ew: ExamWorld, mode: str = "IMMEDIATE", **flags: Any) -> None:
    sets = ", ".join(["review_mode = :mode", *(f"{k} = :{k}" for k in flags)])
    ew.w.execute(f"UPDATE exam.exams SET {sets} WHERE id = :e", e=ew.id, mode=mode, **flags)


def test_the_review_is_off_by_default(world: World) -> None:
    ew = ExamWorld(world, pass_score_pct=70)
    ew.standard()
    attempt = answered(ew)

    result = review(ew, attempt)
    assert result["reviewAvailable"] is False
    assert result["reviewBlockedReason"] == "NEVER"
    assert result["questions"] is None
    assert result["correctCount"] is None
    # Not published: no score anywhere (UC-12 2b).
    assert (result["attempt"]["score"], result["attempt"]["passed"]) == (None, None)
    assert result["resultsPublished"] is False
    assert result["questionCount"] == 4
    assert result["attempt"]["attemptNo"] == 1
    assert (result["attemptsUsed"], result["maxAttempts"]) == (1, 1)

    # Published: the score shows, the questions still do not (3a).
    ew.publish()
    result = review(ew, attempt)
    assert (result["attempt"]["score"], result["attempt"]["maxScore"]) == (7, 10)
    assert result["attempt"]["passed"] is True
    assert result["reviewBlockedReason"] == "NEVER"
    assert result["questions"] is None


def test_review_once_published(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    allow(ew)
    attempt = answered(ew)

    assert review(ew, attempt)["reviewBlockedReason"] == "NOT_PUBLISHED"
    ew.publish()
    result = review(ew, attempt)
    assert result["reviewAvailable"] is True
    assert result["reviewBlockedReason"] is None
    assert result["correctCount"] == 3
    questions = result["questions"]
    assert [q["isCorrect"] for q in questions] == [True, False, True, True]
    assert [q["score"] for q in questions] == [4, 0, 1, 2]
    assert questions[0] == {
        "position": 1,
        "question": {
            "type": "SINGLE",
            "stem": "Nên làm gì?",
            "options": [{"key": "A", "text": "Bấm link"}, {"key": "B", "text": "Báo IT"}],
        },
        "response": {"selectedKeys": ["B"], "textAnswer": None},
        "points": 4,
        "score": 4,
        "isCorrect": True,
        "correctKeys": ["B"],
        "acceptedAnswers": None,
        "explanation": "Vì thế.",
    }
    assert questions[1]["correctKeys"] == ["A", "C"]
    assert questions[3]["acceptedAnswers"] == ["Công nghệ thông tin", "IT"]
    assert questions[3]["correctKeys"] is None


def test_show_flags_pick_what_the_review_holds(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    allow(
        ew,
        review_show_correctness=False,
        review_show_answer=False,
        review_show_explanation=False,
    )
    attempt = answered(ew)
    ew.publish()

    result = review(ew, attempt)
    assert result["reviewAvailable"] is True
    assert result["correctCount"] is None
    for q in result["questions"]:
        assert (q["isCorrect"], q["score"], q["correctKeys"]) == (None, None, None)
        assert (q["acceptedAnswers"], q["explanation"]) == (None, None)
    assert result["questions"][0]["response"]["selectedKeys"] == ["B"]
    # The attempt's own score is not a review setting.
    assert result["attempt"]["score"] == 7


def test_after_close(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    allow(ew, "AFTER_CLOSE")
    ew.publish()
    attempt = answered(ew)

    result = review(ew, attempt)
    assert result["reviewBlockedReason"] == "NOT_CLOSED"
    closes = datetime.fromisoformat(result["reviewAvailableAt"])
    assert closes > datetime.now(UTC)

    world.execute(
        "UPDATE exam.exams SET close_at = now() - interval '1 minute' WHERE id = :e", e=ew.id
    )
    result = review(ew, attempt)
    assert result["reviewAvailable"] is True
    assert result["reviewAvailableAt"] is None

    # Without a closing time it never opens.
    world.execute("UPDATE exam.exams SET close_at = NULL WHERE id = :e", e=ew.id)
    result = review(ew, attempt)
    assert (result["reviewBlockedReason"], result["reviewAvailableAt"]) == ("NOT_CLOSED", None)


def test_pending_grading_has_no_score_and_no_review(world: World) -> None:
    ew = ExamWorld(world)
    ew.fixed(ew.question("SHORT_TEXT", "Quy trình báo sự cố?", accepted=["Báo IT"]), 5)
    allow(ew)
    ew.publish()
    attempt = ew.start()
    ew.save(attempt, 1, {"response": {"textAnswer": "Gọi trưởng phòng"}})
    ew.submit(attempt)

    result = review(ew, attempt)
    assert result["attempt"]["status"] == "PENDING_GRADING"
    assert (result["attempt"]["score"], result["attempt"]["passed"]) == (None, None)
    assert result["reviewBlockedReason"] == "PENDING_GRADING"


def test_no_review_while_taking_an_exam(world: World) -> None:
    ew = ExamWorld(world, max_attempts=2)
    ew.standard()
    allow(ew)
    ew.publish()
    done = answered(ew)
    taking = ew.start()

    result = review(ew, done)
    assert result["reviewBlockedReason"] == "IN_PROGRESS"
    assert result["questions"] is None

    # The attempt in progress itself is not a result yet.
    problem(world.client.get(f"/exam-attempts/{taking['id']}/review"), 409, "ATTEMPT_IN_PROGRESS")

    # Once its time is up, reading it submits it.
    ew.expire(taking)
    result = review(ew, taking)
    assert result["attempt"]["autoSubmitted"] is True
    assert review(ew, done)["reviewAvailable"] is True


def test_no_seb_needed_after_the_exam(world: World) -> None:
    ew = ExamWorld(world, require_seb=True, seb_config_key="c" * 64)
    ew.standard()
    world.execute("UPDATE exam.exams SET require_seb = false WHERE id = :e", e=ew.id)
    attempt = answered(ew)
    world.execute("UPDATE exam.exams SET require_seb = true WHERE id = :e", e=ew.id)
    assert review(ew, attempt)["attempt"]["id"] == attempt["id"]


def test_someone_elses_attempt_is_not_found(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    other = world.user("khac@xlearn.vn", "Người khác")
    started = datetime.now(UTC) - timedelta(hours=1)
    attempt_id = world.insert(
        "exam.exam_attempts",
        exam_id=ew.id,
        user_id=other,
        attempt_no=1,
        status="GRADED",
        started_at=started,
        deadline_at=started + timedelta(minutes=30),
        submitted_at=started + timedelta(minutes=20),
        score=5,
        max_score=10,
        passed=False,
    )
    problem(world.client.get(f"/exam-attempts/{attempt_id}/review"), 404, "NOT_FOUND")
