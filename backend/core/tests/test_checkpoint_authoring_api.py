"""UC-16 2b, editing the in-video questions of a lesson, against PostgreSQL: the draft list, what
learners keep meanwhile, the rules, choosing from the bank and duplicating."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from course_world import World
from sqlalchemy import text
from test_checkpoint_api import VideoWorld
from test_course_outline_api import ok, outline, patch, refused, scalar
from test_course_outline_api import teach as teach
from test_video_lesson_api import MINUTE
from test_video_upload_api import asset, give, teaches

from xlearn_shared.ids import uuid7

Item = dict[str, Any]


@pytest.fixture
def vw(teach: World) -> VideoWorld:
    """The signed-in instructor also learns in it, to see what learners get."""
    result = VideoWorld(teach)
    teaches(teach, result.course)
    teach.enroll(result.course, user_id=teach.instructor)
    return result


def content(stem: str = "Câu mới?", **changes: Any) -> Item:
    return {
        "type": "SINGLE",
        "stem": stem,
        "options": [
            {"id": "a", "text": "Có", "isCorrect": True},
            {"id": "b", "text": "Không", "isCorrect": False},
        ],
        "explanation": None,
        **changes,
    }


def item(at_ms: int, **changes: Any) -> Item:
    return {
        "id": str(uuid7()),
        "atMs": at_ms,
        "showExplanation": True,
        "allowSkip": True,
        "questionId": None,
        "question": None if changes.get("questionId") else content(),
        **changes,
    }


def read(vw: VideoWorld) -> list[Item]:
    result: list[Item] = vw.w.get(f"/authoring/lessons/{vw.lesson}")["checkpoints"]
    return result


def sent(rows: list[Item]) -> list[Item]:
    """As the web sends back what it read."""
    keys = ("id", "atMs", "showExplanation", "allowSkip", "questionId")
    return [
        {**{k: r[k] for k in keys}, "question": r["question"] if r["isEdited"] else None}
        for r in rows
    ]


def save(vw: VideoWorld, items: list[Item]) -> Any:
    return patch(vw.w, vw.lesson, checkpoints=items)


def is_draft(vw: VideoWorld) -> bool:
    query = "SELECT draft_checkpoints IS NOT NULL FROM content.lessons WHERE id = :l"
    return bool(scalar(vw.w, query, l=vw.lesson))


def test_reads_what_learners_have(vw: VideoWorld) -> None:
    question = vw.question()
    checkpoint = vw.checkpoint(MINUTE, question, allow_skip=False)
    vw.checkpoint(2 * MINUTE, status="REMOVED")
    [row] = read(vw)
    assert row == {
        "id": str(checkpoint),
        "atMs": MINUTE,
        "showExplanation": True,
        "allowSkip": False,
        "questionId": str(question),
        "question": {
            "type": "SINGLE",
            "stem": "Câu hỏi bản 1?",
            "options": [
                {"id": "o0", "text": "Bấm link", "isCorrect": False},
                {"id": "o1", "text": "Báo IT", "isCorrect": True},
                {"id": "o2", "text": "Bỏ qua", "isCorrect": False},
            ],
            "explanation": "Vì thế.",
        },
        "isEdited": False,
        "isUsable": True,
        "otherUses": 0,
    }
    ok(save(vw, sent([row])))  # nothing changed: no draft
    assert not is_draft(vw)


def test_changes_wait_for_publishing(vw: VideoWorld) -> None:
    question = vw.question()
    kept, dropped = vw.checkpoint(MINUTE, question), vw.checkpoint(3 * MINUTE)
    before = vw.markers()
    [first, _] = sent(read(vw))
    edited = content("Sửa rồi?", options=[*content()["options"]])
    body = ok(
        save(vw, [item(4 * MINUTE), {**first, "atMs": 2 * MINUTE, "question": edited}]),
    )
    rows = body["checkpoints"]
    assert [(r["atMs"], r["isEdited"], r["question"]["stem"]) for r in rows] == [
        (2 * MINUTE, True, "Sửa rồi?"),
        (4 * MINUTE, True, "Câu mới?"),
    ]
    assert rows[0]["id"] == str(kept)
    assert rows[1]["questionId"] is None

    # Learners and the bank have nothing of it.
    assert vw.markers() == before
    assert {m["id"] for m in before} == {str(kept), str(dropped)}
    vw.w.execute("UPDATE content.lessons SET allow_seek_forward = true WHERE id = :l", l=vw.lesson)
    assert vw.w.get(f"/video-checkpoints/{kept}/question")["question"]["stem"] == "Câu hỏi bản 1?"
    assert scalar(vw.w, "SELECT count(*) FROM bank.question_versions") == 2

    preview = vw.w.get(f"/authoring/lessons/{vw.lesson}/preview")
    markers, asked = preview["lesson"]["video"]["checkpoints"], preview["checkpointQuestions"]
    assert [m["atMs"] for m in markers] == [2 * MINUTE, 4 * MINUTE]
    assert [q["checkpointId"] for q in asked] == [m["id"] for m in markers]
    assert [q["question"] for q in asked] == [r["question"] for r in read(vw)]
    assert scalar(vw.w, "SELECT count(*) FROM learning.question_attempts") == 0
    [lesson] = outline(vw.w, vw.course)["modules"][0]["lessons"]
    assert (lesson["questionCount"], lesson["hasUnpublishedChanges"]) == (2, True)

    ok(save(vw, []))
    assert read(vw) == []
    assert len(vw.markers()) == 2


def test_back_to_what_learners_have_is_no_draft(vw: VideoWorld) -> None:
    vw.checkpoint(MINUTE)
    original = sent(read(vw))
    ok(save(vw, []))
    assert is_draft(vw)
    text_as_in_bank = {
        **original[0],
        "question": content(
            "Câu hỏi bản 1?",
            explanation="Vì thế.",
            options=[
                {"id": "o0", "text": "Bấm link", "isCorrect": False},
                {"id": "o1", "text": "Báo IT", "isCorrect": True},
                {"id": "o2", "text": "Bỏ qua", "isCorrect": False},
            ],
        ),
    }
    ok(save(vw, [text_as_in_bank]))
    assert not is_draft(vw)


def test_another_question_makes_another_checkpoint(vw: VideoWorld) -> None:
    checkpoint = vw.checkpoint(MINUTE)
    [row] = sent(read(vw))
    other = vw.question()
    [now] = ok(save(vw, [{**row, "questionId": str(other)}]))["checkpoints"]
    assert now["id"] != str(checkpoint)
    [again] = ok(save(vw, sent([now])))["checkpoints"]  # and keeps its new id
    assert again["id"] == now["id"]


def test_times(vw: VideoWorld) -> None:
    refused(save(vw, [item(MINUTE), item(MINUTE + 9_999)]), 422, "CHECKPOINT_TOO_CLOSE")
    refused(save(vw, [item(8 * MINUTE)]), 422, "CHECKPOINT_OUT_OF_RANGE")
    ok(save(vw, [item(MINUTE + 10_000), item(MINUTE), item(0), item(8 * MINUTE - 1)]))
    assert [r["atMs"] for r in read(vw)] == [0, MINUTE, MINUTE + 10_000, 8 * MINUTE - 1]


def test_video_must_be_ready_and_long_enough(vw: VideoWorld) -> None:
    ok(save(vw, [item(MINUTE)]))
    ok(give(vw.w, vw.lesson, asset(vw.w, "PROCESSING")))
    items = sent(read(vw))  # still there
    refused(save(vw, items), 409, "VIDEO_NOT_READY")
    ok(give(vw.w, vw.lesson, asset(vw.w)))  # five seconds
    refused(save(vw, items), 422, "CHECKPOINT_OUT_OF_RANGE")
    preview = vw.w.get(f"/authoring/lessons/{vw.lesson}/preview")
    assert preview["lesson"]["video"]["checkpoints"] == preview["checkpointQuestions"] == []
    ok(patch(vw.w, vw.lesson, title="Đổi tên"))  # the rest can be saved
    ok(save(vw, []))


def test_which_questions(vw: VideoWorld) -> None:
    foreign = vw.question(course=vw.w.course("Khóa khác"))
    for question in (
        foreign,
        vw.question(status="DRAFT"),
        vw.question(status="RETIRED"),
        vw.question(usage="EXAM"),
        vw.question("FILL"),
        uuid7(),
    ):
        refused(save(vw, [item(MINUTE, questionId=str(question))]), 422, "QUESTION_NOT_ELIGIBLE")
    good = str(vw.question(usage="BOTH"))
    twice = [item(MINUTE, questionId=good), item(2 * MINUTE, questionId=good)]
    refused(save(vw, twice), 422, "QUESTION_ALREADY_USED")
    ok(save(vw, twice[:1]))


def test_retired_question_can_stay(vw: VideoWorld) -> None:
    question = vw.question()
    vw.checkpoint(MINUTE, question)
    vw.w.execute("UPDATE bank.questions SET status = 'RETIRED' WHERE id = :q", q=question)
    [row] = read(vw)
    assert row["isUsable"] is False
    ok(save(vw, [*sent([row]), item(2 * MINUTE)]))


@pytest.mark.parametrize(
    "question",
    [
        content(" "),
        content(options=content()["options"][:1]),
        content(options=[{**o, "isCorrect": False} for o in content()["options"]]),
        content(options=[{**o, "isCorrect": True} for o in content()["options"]]),
        content(options=[{**o, "id": "a"} for o in content()["options"]]),
        content(type="FILL"),
        content("a\x00"),
        None,
    ],
)
def test_bad_question(vw: VideoWorld, question: Any) -> None:
    refused(save(vw, [item(MINUTE, question=question)]), 400, "VALIDATION_FAILED")


def test_bad_lists(vw: VideoWorld) -> None:
    same = item(MINUTE)
    refused(save(vw, [same, {**same, "atMs": 2 * MINUTE}]), 400, "VALIDATION_FAILED")
    question = vw.question()
    changed = item(MINUTE, questionId=str(question), question=content(type="MULTI"))
    refused(save(vw, [changed]), 400, "VALIDATION_FAILED")
    theirs = VideoWorld(vw.w)
    taken = item(MINUTE, id=str(theirs.checkpoint(MINUTE)))
    refused(save(vw, [taken]), 400, "VALIDATION_FAILED")
    [lesson] = vw.w.lessons(teaches(vw.w, vw.w.course("Bài chữ")), "PUBLISHED")
    refused(patch(vw.w, lesson, checkpoints=[]), 400, "VALIDATION_FAILED")


def test_other_uses(vw: VideoWorld) -> None:
    question = vw.question()
    vw.checkpoint(MINUTE, question)
    other = VideoWorld(vw.w)
    vw.w.insert(
        "content.video_checkpoints",
        lesson_id=other.lesson,
        at_ms=0,
        question_id=question,
        created_by=vw.w.instructor,
    )
    assert [r["otherUses"] for r in read(vw)] == [1]


def test_choosing_from_the_bank(vw: VideoWorld) -> None:
    older, newer = vw.question(), vw.question("TRUE_FALSE", [("Đúng", True), ("Sai", False)])
    vw.version(newer, 2, [("Đúng", False), ("Sai", True)])
    vw.w.execute(
        "UPDATE bank.questions SET current_version_id = "
        "(SELECT id FROM bank.question_versions WHERE question_id = :q AND version_no = 2) "
        "WHERE id = :q",
        q=newer,
    )
    vw.w.execute(
        "UPDATE bank.questions SET created_at = now() - interval '1 day' WHERE id = :q", q=older
    )
    for unusable in ("DRAFT", "RETIRED"):
        vw.question(status=unusable)
    vw.question(usage="EXAM")
    vw.question("FILL")
    topic = vw.w.insert(
        "content.topics", course_id=vw.course, name="Phishing", created_by=vw.w.instructor
    )
    with vw.w.engine.begin() as conn:
        conn.execute(
            text("INSERT INTO bank.question_topics (question_id, topic_id) VALUES (:q, :t)"),
            {"q": older, "t": topic},
        )
    vw.checkpoint(MINUTE, older)

    path = f"/courses/{vw.course}/checkpoint-questions"
    body = vw.w.get(path)
    assert [(i["questionId"], i["uses"]) for i in body["items"]] == [
        (str(newer), 0),
        (str(older), 1),
    ]
    assert body["totalCount"] == 2
    assert body["topics"] == [{"id": str(topic), "name": "Phishing"}]
    assert [i["questionId"] for i in vw.w.get(path, q="cau 2")["items"]] == [str(newer)]
    assert [i["questionId"] for i in vw.w.get(path, topicId=topic)["items"]] == [str(older)]
    refused(
        vw.w.client.get(f"/courses/{vw.w.course('Khác')}/checkpoint-questions"), 404, "NOT_FOUND"
    )


@pytest.mark.parametrize("status", ["PUBLISHED", "DRAFT"])
@pytest.mark.parametrize("bank", [True, False])
def test_duplicate(vw: VideoWorld, status: str, bank: bool) -> None:
    vw.checkpoint(MINUTE)
    [live] = sent(read(vw))
    drafted: list[Item] = [{**live, "atMs": 2 * MINUTE}, item(4 * MINUTE)]
    ok(save(vw, drafted))
    vw.w.execute("UPDATE content.lessons SET status = CAST(:s AS content.content_status) "
                 "WHERE id = :l", s=status, l=vw.lesson)  # fmt: skip
    body = {"title": "Bản sao", "includeQuestionBank": bank}
    copy = ok(vw.w.client.post(f"/courses/{vw.course}/duplicate", json=body), 201)["id"]
    [module] = outline(vw.w, uuid.UUID(copy))["modules"]
    copied = vw.w.get(f"/authoring/lessons/{module['lessons'][0]['id']}")["checkpoints"]
    if not bank:
        assert copied == []
        return
    # What learners have, or the draft of a lesson they do not have.
    times = [MINUTE] if status == "PUBLISHED" else [2 * MINUTE, 4 * MINUTE]
    assert [c["atMs"] for c in copied] == times
    assert not {c["id"] for c in copied} & {i["id"] for i in drafted}
    assert copied[0]["questionId"] not in (None, live["questionId"])
