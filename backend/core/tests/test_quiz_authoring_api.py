"""UC-16 step 3, editing a quiz lesson."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from course_world import EMAIL, World
from test_course_management_api import sign_in, teaches
from test_course_outline_api import ok, patch, refused, scalar
from test_course_outline_api import teach as teach
from test_quiz_attempt_api import QuizWorld

Item = dict[str, Any]
TEACHER = "gv@x.internal"
YES_NO = [("Có", True), ("Không", False)]


@pytest.fixture
def quiz(teach: World) -> QuizWorld:
    """Published, with its four questions and 10 points."""
    qw = QuizWorld(teach)
    teaches(teach, qw.course)
    qw.standard()
    return qw


def read(world: World, lesson: Any) -> Item:
    result: Item = world.get(f"/authoring/lessons/{lesson}")["quiz"]
    return result


def draft(world: World, lesson: Any) -> Item:
    """As it is, to change and send back."""
    now = read(world, lesson)
    keys = ("questionId", "topicId", "points")
    return {"settings": now["settings"], "slots": [{k: s[k] for k in keys} for s in now["slots"]]}


def fixed(question: Any, points: float = 1) -> Item:
    return {"questionId": str(question), "topicId": None, "points": points}


def drawn(topic: Any, points: float = 1) -> Item:
    return {"questionId": None, "topicId": str(topic), "points": points}


def save(world: World, lesson: Any, sent: Item) -> Item:
    result: Item = ok(patch(world, lesson, quiz=sent))["quiz"]
    return result


def attempt(quiz: QuizWorld) -> Item:
    sign_in(quiz.w, EMAIL)
    result = quiz.submit(quiz.start())
    sign_in(quiz.w, TEACHER)
    return result


def test_reads_settings_and_questions(teach: World, quiz: QuizWorld) -> None:
    """Total points, number of attempts and topics short of questions included."""
    quiz.random(2)
    body = read(teach, quiz.lesson)
    assert body["settings"] == {
        "opensAt": None,
        "closesAt": None,
        "timeLimitMinutes": None,
        "maxAttempts": None,
        "gradingMethod": "HIGHEST",
        "passScore": 0,
        "shuffleQuestions": False,
        "shuffleOptions": False,
        "reviewPolicy": "AFTER_SUBMIT",
        "reviewShowCorrectness": True,
        "reviewShowAnswer": True,
        "reviewShowExplanation": True,
    }
    assert [s["points"] for s in body["slots"]] == [4, 3, 1, 2, 2]
    first, last = body["slots"][0], body["slots"][-1]
    assert first["question"] == {"type": "SINGLE", "stem": "Nên làm gì?"}
    assert (first["topicId"], first["topicName"], first["isUsable"]) == (None, None, True)
    assert (last["question"], last["topicName"]) == (None, "Phishing")
    assert (body["totalPoints"], body["attemptCount"], body["attemptUserCount"]) == (12, 0, 0)
    assert body["shortTopics"] == [
        {"topicId": str(quiz.topic), "topicName": "Phishing", "needed": 1, "available": 0}
    ]
    attempt(quiz)
    attempt(quiz)
    body = read(teach, quiz.lesson)
    assert (body["attemptCount"], body["attemptUserCount"]) == (2, 1)
    teach.execute(
        "UPDATE bank.questions SET status = 'RETIRED' WHERE id = :q", q=first["questionId"]
    )
    assert not read(teach, quiz.lesson)["slots"][0]["isUsable"]
    # Only quizzes have one.
    assert teach.get(f"/authoring/lessons/{quiz.other}")["quiz"] is None
    refused(patch(teach, quiz.other, quiz=draft(teach, quiz.lesson)), 400, "VALIDATION_FAILED")


def test_saves_settings(teach: World, quiz: QuizWorld) -> None:
    """Closing before opening and a pass score above the total are refused."""
    sent = draft(teach, quiz.lesson)
    wanted = {
        "opensAt": "2027-01-01T01:00:00Z",
        "closesAt": "2027-01-31T16:59:00Z",
        "timeLimitMinutes": 20,
        "maxAttempts": 3,
        "gradingMethod": "AVERAGE",
        "passScore": 7.5,
        "shuffleQuestions": True,
        "shuffleOptions": True,
        "reviewPolicy": "AFTER_CLOSE",
        "reviewShowCorrectness": True,
        "reviewShowAnswer": False,
        "reviewShowExplanation": False,
    }
    assert save(teach, quiz.lesson, {**sent, "settings": wanted})["settings"] == wanted
    assert read(teach, quiz.lesson)["settings"] == wanted

    for wrong in (
        {"closesAt": "2027-01-01T01:00:00Z"},
        {"closesAt": "2026-12-31T00:00:00Z"},
        {"passScore": 10.5},
        {"passScore": -1},
        {"timeLimitMinutes": 0},
        {"maxAttempts": 0},
        {"gradingMethod": "BEST"},
        {"opensAt": "2027-01-01T01:00:00"},
    ):
        body = {**sent, "settings": {**wanted, **wrong}}
        refused(patch(teach, quiz.lesson, quiz=body), 400, "VALIDATION_FAILED")
    assert read(teach, quiz.lesson)["settings"] == wanted
    # The total follows the questions sent along.
    fewer = {"settings": wanted, "slots": sent["slots"][:2]}
    refused(patch(teach, quiz.lesson, quiz=fewer), 400, "VALIDATION_FAILED")


def test_saves_fixed_and_random_questions_in_order(teach: World, quiz: QuizWorld) -> None:
    """Points per question; each question once."""
    sent = draft(teach, quiz.lesson)
    added = quiz.question("SINGLE", "Câu mới", options=YES_NO)
    slots = [drawn(quiz.topic, 1.5), sent["slots"][3], fixed(added, 2.25), drawn(quiz.topic, 1.5)]
    body = save(teach, quiz.lesson, {**sent, "slots": slots})
    assert draft(teach, quiz.lesson)["slots"] == slots
    assert body["totalPoints"] == 7.25
    assert body["slots"][2]["question"]["stem"] == "Câu mới"

    twice = {**sent, "slots": [fixed(added), fixed(added, 2)]}
    refused(patch(teach, quiz.lesson, quiz=twice), 422, "QUESTION_ALREADY_USED")
    for wrong in (
        fixed(added, 0),
        fixed(added, 0.125),
        {"questionId": None, "topicId": None, "points": 1},
        {**fixed(added), "topicId": str(quiz.topic)},
        drawn(uuid.uuid4()),
    ):
        body = {**sent, "slots": [wrong]}
        refused(patch(teach, quiz.lesson, quiz=body), 400, "VALIDATION_FAILED")
    assert draft(teach, quiz.lesson)["slots"] == slots
    # Used in a draft: neither the question nor the topic looks free in the bank.
    uses = teach.get(f"/questions/{added}")["uses"]
    assert [(u["kind"], u["id"]) for u in uses] == [("QUIZ", str(quiz.lesson))]
    refused(teach.client.delete(f"/topics/{quiz.topic}"), 409, "TOPIC_IN_USE")


def test_refuses_questions_a_quiz_cannot_ask(teach: World, quiz: QuizWorld) -> None:
    """SHORT_TEXT, not APPROVED, usage EXAM, or of another course: 422 QUESTION_NOT_ELIGIBLE."""
    sent = draft(teach, quiz.lesson)
    exam_only = quiz.question("SINGLE", "Chỉ thi", options=YES_NO)
    teach.execute("UPDATE bank.questions SET usage = 'EXAM' WHERE id = :q", q=exam_only)
    elsewhere = quiz.question("SINGLE", "Khóa khác", options=YES_NO)
    teach.execute(
        "UPDATE bank.questions SET course_id = :c WHERE id = :q",
        c=teaches(teach, teach.course("Khác")),
        q=elsewhere,
    )
    for question in (
        quiz.question("SHORT_TEXT", "Trình bày", accepted=["x"]),
        quiz.question("SINGLE", "Nháp", options=YES_NO, status="DRAFT"),
        quiz.question("SINGLE", "Ngưng", options=YES_NO, status="RETIRED"),
        exam_only,
        elsewhere,
        uuid.uuid4(),
    ):
        body = {**sent, "slots": [*sent["slots"], fixed(question)]}
        refused(patch(teach, quiz.lesson, quiz=body), 422, "QUESTION_NOT_ELIGIBLE")

    # One already in the quiz may stay when it is retired later; once out it cannot come back.
    gone = sent["slots"][0]["questionId"]
    teach.execute("UPDATE bank.questions SET status = 'RETIRED' WHERE id = :q", q=gone)
    save(teach, quiz.lesson, {**sent, "slots": sent["slots"][::-1]})
    save(teach, quiz.lesson, {**sent, "slots": sent["slots"][1:]})
    refused(patch(teach, quiz.lesson, quiz=sent), 422, "QUESTION_NOT_ELIGIBLE")


def test_a_random_question_is_never_a_short_text(teach: World, quiz: QuizWorld) -> None:
    """A topic may hold some, for exams."""
    quiz.question("SHORT_TEXT", "Trình bày", accepted=["x"], topic=True)
    quiz.random()
    assert read(teach, quiz.lesson)["shortTopics"][0]["available"] == 0
    sign_in(teach, EMAIL)
    assert len(quiz.start()["questions"]) == 4


def test_changes_wait_for_publishing(teach: World, quiz: QuizWorld) -> None:
    """Learners keep the old settings and questions; hasUnpublishedChanges is set."""

    def pending() -> tuple[bool, bool]:
        tree = teach.get(f"/authoring/courses/{quiz.course}/outline")
        lessons = {le["id"]: le for m in tree["modules"] for le in m["lessons"]}
        course = teach.get("/authoring/courses")["items"][0]
        return lessons[str(quiz.lesson)]["hasUnpublishedChanges"], course["hasUnpublishedChanges"]

    before = draft(teach, quiz.lesson)
    assert pending() == (False, False)
    sent = {
        "settings": {**before["settings"], "maxAttempts": 1, "timeLimitMinutes": 5},
        "slots": before["slots"][:1],
    }
    save(teach, quiz.lesson, sent)
    assert pending() == (True, True)
    tree = teach.get(f"/authoring/courses/{quiz.course}/outline")
    [row] = [le for m in tree["modules"] for le in m["lessons"] if le["id"] == str(quiz.lesson)]
    assert (row["questionCount"], row["timeLimitMinutes"], row["maxAttempts"]) == (1, 5, 1)

    sign_in(teach, EMAIL)
    intro = quiz.intro()
    assert (intro["questionCount"], intro["maxAttempts"], intro["timeLimitMinutes"]) == (
        4,
        None,
        None,
    )
    assert len(quiz.start()["questions"]) == 4
    sign_in(teach, TEACHER)

    # The attempt has locked the questions: the draft of them is dropped, the settings stay.
    now = draft(teach, quiz.lesson)
    assert (now["slots"], now["settings"]) == (before["slots"], sent["settings"])
    # Back to what learners have: nothing is waiting any more.
    save(teach, quiz.lesson, before)
    assert scalar(teach, "SELECT draft_quiz FROM content.lessons WHERE id = :l", l=quiz.lesson) is (
        None
    )
    assert pending() == (False, False)


def test_a_stale_save_is_refused(teach: World, quiz: QuizWorld) -> None:
    """412, nothing written."""
    tag = teach.client.get(f"/authoring/lessons/{quiz.lesson}").headers["ETag"]
    sent = draft(teach, quiz.lesson)
    first = {**sent, "settings": {**sent["settings"], "maxAttempts": 2}}
    save(teach, quiz.lesson, first)
    late = teach.client.patch(
        f"/lessons/{quiz.lesson}",
        json={"title": "Tên mới", "quiz": {**sent, "slots": []}},
        headers={"If-Match": tag},
    )
    refused(late, 412, "PRECONDITION_FAILED")
    assert draft(teach, quiz.lesson) == first
    assert teach.get(f"/authoring/lessons/{quiz.lesson}")["title"] != "Tên mới"
    # Saved with the rest of the lesson, or not at all.
    wrong = {**sent, "settings": {**sent["settings"], "passScore": 99}}
    refused(patch(teach, quiz.lesson, title="Tên mới", quiz=wrong), 400, "VALIDATION_FAILED")
    assert teach.get(f"/authoring/lessons/{quiz.lesson}")["title"] != "Tên mới"


def test_questions_are_locked_once_attempted(teach: World, quiz: QuizWorld) -> None:
    """Adding, removing, moving and points answer 409 QUIZ_HAS_ATTEMPTS; settings still save."""
    attempt(quiz)
    sent = draft(teach, quiz.lesson)
    slots = sent["slots"]
    added = quiz.question("SINGLE", "Thêm", options=YES_NO)
    for changed in (
        [*slots, fixed(added)],
        [*slots, drawn(quiz.topic)],
        slots[1:],
        slots[::-1],
        [{**slots[0], "points": 5}, *slots[1:]],
    ):
        body = {**sent, "slots": changed}
        refused(patch(teach, quiz.lesson, quiz=body), 409, "QUIZ_HAS_ATTEMPTS")
    body = save(teach, quiz.lesson, {**sent, "settings": {**sent["settings"], "passScore": 6}})
    assert body["settings"]["passScore"] == 6
    assert draft(teach, quiz.lesson)["slots"] == slots


def test_warns_when_a_topic_is_short_of_questions(teach: World, quiz: QuizWorld) -> None:
    """A warning, not an error, while editing."""
    sent = draft(teach, quiz.lesson)
    one = quiz.question("SINGLE", "Một", options=YES_NO, topic=True)
    quiz.question("SINGLE", "Hai", options=YES_NO, topic=True)
    quiz.question("SINGLE", "Nháp", options=YES_NO, topic=True, status="DRAFT")
    two = [drawn(quiz.topic), drawn(quiz.topic)]
    assert save(teach, quiz.lesson, {**sent, "slots": two})["shortTopics"] == []
    # A fixed question is not drawn a second time.
    body = save(teach, quiz.lesson, {**sent, "slots": [fixed(one), *two]})
    assert [(t["needed"], t["available"]) for t in body["shortTopics"]] == [(2, 1)]
    assert [s["isUsable"] for s in body["slots"]] == [True, True, True]


def test_preview_and_duplicate_use_the_draft(teach: World, quiz: QuizWorld) -> None:
    """The copy of a quiz never published takes its draft."""
    quiz.question("SINGLE", "Theo topic", options=YES_NO, topic=True)
    before = draft(teach, quiz.lesson)
    sent = {
        "settings": {
            **before["settings"],
            "opensAt": "2027-01-01T00:00:00Z",
            "passScore": 4,
            "maxAttempts": 2,
        },
        "slots": [before["slots"][0], drawn(quiz.topic, 3)],
    }
    save(teach, quiz.lesson, sent)
    shown = teach.get(f"/authoring/lessons/{quiz.lesson}/preview")["quiz"]
    assert (shown["questionCount"], shown["totalPoints"], shown["passScore"]) == (2, 7, 4)
    assert (shown["maxAttempts"], shown["opensAt"]) == (2, "2027-01-01T00:00:00Z")

    def copy() -> Item:
        course = ok(
            teach.client.post(
                f"/courses/{quiz.course}/duplicate",
                json={"title": "Bản sao", "includeQuestionBank": True},
            ),
            201,
        )["id"]
        lesson = scalar(
            teach, "SELECT id FROM content.lessons WHERE course_id = :c AND type = 'QUIZ'", c=course
        )
        return read(teach, lesson)

    # Published: what learners have.
    copied = copy()
    assert [s["points"] for s in copied["slots"]] == [4, 3, 1, 2]
    assert copied["settings"] == before["settings"]
    teach.execute("UPDATE content.lessons SET status = 'DRAFT' WHERE id = :l", l=quiz.lesson)
    copied = copy()
    assert [(s["points"], s["topicName"]) for s in copied["slots"]] == [(4, None), (3, "Phishing")]
    assert copied["slots"][0]["question"]["stem"] == "Nên làm gì?"
    assert copied["slots"][0]["questionId"] != before["slots"][0]["questionId"]
    # Without its dates.
    assert copied["settings"] == {**sent["settings"], "opensAt": None}
    assert copied["shortTopics"] == []
