"""UC-19, the question bank of a course (without AI)."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from course_world import EMAIL, World
from test_course_management_api import sign_in, teaches, with_role
from test_course_outline_api import ok, refused, scalar
from test_course_outline_api import teach as teach
from test_exam_list_api import exam
from test_quiz_attempt_api import QuizWorld

Item = dict[str, Any]
TEACHER = "gv@x.internal"


def option(id_: str, text: str, right: bool = False) -> Item:
    return {"id": id_, "text": text, "isCorrect": right}


YES_NO = [option("a", "Có", True), option("b", "Không")]


def content(stem: str = "Có nên bấm link lạ?", **values: Any) -> Item:
    return {
        "stem": stem,
        "options": YES_NO,
        "acceptedAnswers": [],
        "explanation": None,
        **values,
    }


def question(type_: str = "SINGLE", **values: Any) -> Item:
    return {
        "type": type_,
        "usage": "PRACTICE",
        "difficulty": "EASY",
        "topicIds": [],
        "content": content(),
        **values,
    }


@pytest.fixture
def course(teach: World) -> uuid.UUID:
    return teaches(teach, teach.course("An toàn thông tin"))


def create(world: World, course: uuid.UUID, **values: Any) -> Item:
    res = world.client.post(f"/courses/{course}/questions", json=question(**values))
    result: Item = ok(res, 201)
    return result


def add_topic(world: World, course: uuid.UUID, name: str) -> str:
    id_: str = ok(world.client.post(f"/courses/{course}/topics", json={"name": name}), 201)["id"]
    return id_


def patch(world: World, id_: Any, tag: str | None = None, **values: Any) -> Any:
    tag = tag or world.client.get(f"/questions/{id_}").headers["ETag"]
    return world.client.patch(f"/questions/{id_}", json=values, headers={"If-Match": tag})


def set_status(world: World, id_: Any, status: str) -> Item:
    result: Item = ok(world.client.put(f"/questions/{id_}/status", json={"status": status}))
    return result


def test_topics_are_listed_with_their_question_counts(teach: World, course: uuid.UUID) -> None:
    """Adding and renaming a topic; a name used twice in the course is refused."""
    first = add_topic(teach, course, "  Phishing ")
    second = add_topic(teach, course, "Mật khẩu")
    create(teach, course, topicIds=[first], approve=True)
    create(teach, course, topicIds=[first, second])
    assert teach.get(f"/courses/{course}/topics") == [
        {"id": first, "name": "Phishing", "questionCount": 2, "approvedCount": 1},
        {"id": second, "name": "Mật khẩu", "questionCount": 1, "approvedCount": 0},
    ]

    taken = teach.client.post(f"/courses/{course}/topics", json={"name": "mat  KHAU"})
    refused(taken, 409, "TOPIC_NAME_TAKEN")
    refused(
        teach.client.patch(f"/topics/{second}", json={"name": "PHISHING"}), 409, "TOPIC_NAME_TAKEN"
    )
    renamed = ok(teach.client.patch(f"/topics/{second}", json={"name": "MẬT KHẨU"}))
    assert (renamed["name"], renamed["questionCount"]) == ("MẬT KHẨU", 1)
    refused(teach.client.patch(f"/topics/{second}", json={"name": "  "}), 400, "VALIDATION_FAILED")
    # Another course may use the name.
    add_topic(teach, teaches(teach, teach.course("Khác")), "Phishing")


def test_a_topic_in_use_cannot_be_deleted(teach: World, course: uuid.UUID) -> None:
    """409 TOPIC_IN_USE while a question, a quiz slot or an exam rule points at it."""
    asked, drawn, examined, free = (
        add_topic(teach, course, name) for name in ("Hỏi", "Quiz", "Thi", "Trống")
    )
    create(teach, course, topicIds=[asked])
    [lesson] = teach.lessons(course, "PUBLISHED")
    teach.execute("UPDATE content.lessons SET type = 'QUIZ' WHERE id = :l", l=lesson)
    teach.execute(
        "INSERT INTO content.quizzes (lesson_id, updated_by) VALUES (:l, :u)",
        l=lesson,
        u=teach.instructor,
    )
    teach.insert(
        "content.quiz_slots", lesson_id=lesson, position=1, kind="RANDOM", topic_id=drawn, points=1
    )
    teach.insert(
        "exam.exam_rules",
        exam_id=exam(teach, "Thi", course_id=course),
        topic_id=examined,
        question_count=1,
        points_each=1,
    )
    for topic in (asked, drawn, examined):
        refused(teach.client.delete(f"/topics/{topic}"), 409, "TOPIC_IN_USE")

    # A copy of the topic in a duplicated course does not hold it back, and stays.
    other = teaches(teach, teach.course("Bản sao"))
    copy = teach.insert(
        "content.topics",
        course_id=other,
        name="Trống",
        copied_from_id=free,
        created_by=teach.instructor,
    )
    assert teach.client.delete(f"/topics/{free}").status_code == 204
    names = [t["name"] for t in teach.get(f"/courses/{course}/topics")]
    assert names == ["Hỏi", "Quiz", "Thi"]
    assert [t["id"] for t in teach.get(f"/courses/{other}/topics")] == [str(copy)]


def test_only_those_who_manage_the_course_reach_its_bank(teach: World, course: uuid.UUID) -> None:
    """A learner gets 403; an instructor of another course 404; an admin gets in."""
    topic = add_topic(teach, course, "Phishing")
    asked = create(teach, course)["id"]
    calls: list[tuple[str, str, Any]] = [
        ("GET", f"/courses/{course}/topics", None),
        ("POST", f"/courses/{course}/topics", {"name": "Mới"}),
        ("PATCH", f"/topics/{topic}", {"name": "Tên khác"}),
        ("GET", f"/courses/{course}/questions", None),
        ("POST", f"/courses/{course}/questions", question()),
        ("POST", f"/courses/{course}/question-imports", {"rows": [{"row": 1}]}),
        ("POST", f"/courses/{course}/question-imports/preview", {"rows": [{"row": 1}]}),
        ("GET", f"/questions/{asked}", None),
        ("PATCH", f"/questions/{asked}", {"usage": "BOTH"}),
        ("PUT", f"/questions/{asked}/status", {"status": "APPROVED"}),
        ("GET", f"/questions/{asked}/versions", None),
        ("DELETE", f"/topics/{topic}", None),
    ]

    def statuses() -> set[int]:
        return {
            teach.client.request(method, path, json=body, headers={"If-Match": '"x"'}).status_code
            for method, path, body in calls
        }

    sign_in(teach, EMAIL)
    assert statuses() == {403}
    with_role(teach, teach.user("gv2@x.internal", "Lê Giảng Viên"), "INSTRUCTOR")
    sign_in(teach, "gv2@x.internal")
    assert statuses() == {404}
    with_role(teach, teach.user("qt@x.internal", "Quản Trị"), "ADMIN")
    sign_in(teach, "qt@x.internal")
    assert statuses() == {200, 201, 204, 412}


def test_list_filters_and_pages(teach: World, course: uuid.UUID) -> None:
    """Topic, difficulty, type, status, source, usage and text; totalCount and counts by status."""
    topic = add_topic(teach, course, "Phishing")
    link = create(teach, course, topicIds=[topic], approve=True)["id"]
    fill = create(
        teach,
        course,
        type_="FILL",
        difficulty="HARD",
        usage="BOTH",
        content=content("Xác thực ___ yếu tố", options=[], acceptedAnswers=["hai"]),
    )["id"]
    old = create(teach, course, content=content("Câu cũ"))["id"]
    set_status(teach, old, "RETIRED")
    teach.execute("UPDATE bank.questions SET source = 'IMPORT' WHERE id = :q", q=old)
    create(teach, teaches(teach, teach.course("Khác")))

    def found(**params: Any) -> list[str]:
        page = teach.get(f"/courses/{course}/questions", **params)
        assert page["totalCount"] == len(page["items"])
        return [q["id"] for q in page["items"]]

    assert found() == [old, fill, link]
    assert found(topicId=topic) == [link]
    assert found(difficulty="HARD") == [fill]
    assert found(type="SINGLE") == [old, link]
    assert found(status="DRAFT") == [fill]
    assert found(source="IMPORT") == [old]
    assert found(usage="BOTH") == [fill]
    assert found(q="xac THUC") == [fill]
    assert found(q="không có") == []

    page = teach.get(f"/courses/{course}/questions", limit=2, type="SINGLE", status="APPROVED")
    # Counts keep the other filters but not the status.
    assert page["counts"] == {"all": 2, "draft": 0, "approved": 1, "rejected": 0, "retired": 1}
    assert page["totalCount"] == 1
    [row] = page["items"]
    assert row["topics"] == [{"id": topic, "name": "Phishing"}]
    assert (row["answerCount"], row["correctPct"]) == (0, None)

    first = teach.get(f"/courses/{course}/questions", limit=2)
    assert first["page"]["hasMore"]
    rest = teach.get(f"/courses/{course}/questions", limit=2, cursor=first["page"]["nextCursor"])
    assert [q["id"] for q in first["items"] + rest["items"]] == [old, fill, link]
    assert (rest["page"]["hasMore"], rest["totalCount"]) == (False, 3)


def test_list_gives_only_what_can_be_used_there(teach: World, course: uuid.UUID) -> None:
    """`usableIn` goes by type and usage, `exclude` leaves out what is chosen already."""
    words = content(options=[], acceptedAnswers=["hai"])
    single = create(teach, course)["id"]
    fill = create(teach, course, type_="FILL", usage="BOTH", content=words)["id"]
    essay = create(teach, course, type_="SHORT_TEXT", usage="BOTH", content=words)["id"]
    exam_only = create(teach, course, usage="EXAM")["id"]

    def found(**params: Any) -> list[str]:
        page = teach.get(f"/courses/{course}/questions", **params)
        assert page["totalCount"] == len(page["items"])
        return [q["id"] for q in page["items"]]

    assert found(usableIn="QUIZ") == [fill, single]
    assert found(usableIn="VIDEO") == [single]
    assert found(usableIn="EXAM") == [exam_only, essay, fill]
    assert found(usableIn="EXAM", exclude=[essay, fill]) == [exam_only]
    assert found(exclude=[str(uuid.uuid4()) for _ in range(200)]) == [
        exam_only,
        essay,
        fill,
        single,
    ]
    too_many = [str(uuid.uuid4()) for _ in range(201)]
    refused(
        teach.client.get(f"/courses/{course}/questions", params={"exclude": too_many}),
        400,
        "VALIDATION_FAILED",
    )


def test_creates_every_type_of_question(teach: World, course: uuid.UUID) -> None:
    """SINGLE, MULTI, TRUE_FALSE, FILL, SHORT_TEXT, as DRAFT or approved at once."""
    asked = {
        "SINGLE": content(explanation="Vì thế."),
        "MULTI": content(options=[*YES_NO, option("c", "Có thể", True)]),
        "TRUE_FALSE": content(options=[option("t", "Đúng"), option("f", "Sai", True)]),
        "FILL": content(options=[], acceptedAnswers=["CNTT", "IT"]),
        "SHORT_TEXT": content(options=[]),
    }
    for type_, body in asked.items():
        draft = create(teach, course, type_=type_, content=body)
        assert (draft["type"], draft["status"], draft["source"]) == (type_, "DRAFT", "MANUAL")
        assert (draft["content"], draft["versionNo"], draft["uses"]) == (body, 1, [])
        approved = create(teach, course, type_=type_, content=body, approve=True)
        assert approved["status"] == "APPROVED"
        assert teach.get(f"/questions/{approved['id']}") == approved
    # Graded as the bank stores it.
    stored = scalar(
        teach,
        "SELECT options FROM bank.question_versions v JOIN bank.questions q"
        " ON q.current_version_id = v.id WHERE q.type = 'TRUE_FALSE' LIMIT 1",
    )
    assert stored == [
        {"id": "t", "text": "Đúng", "is_correct": False},
        {"id": "f", "text": "Sai", "is_correct": True},
    ]


@pytest.mark.parametrize(
    ("type_", "body"),
    [
        ("SINGLE", {"options": [option("a", "Có"), option("b", "Không")]}),
        ("SINGLE", {"options": [option("a", "Có", True), option("b", "Không", True)]}),
        ("SINGLE", {"options": [option("a", "Có", True)]}),
        ("SINGLE", {"options": [option("a", "Có", True), option("a", "Không")]}),
        ("SINGLE", {"options": [option("a", "Có", True), option("b", "  ")]}),
        ("SINGLE", {"acceptedAnswers": ["Có"]}),
        ("SINGLE", {"stem": "   "}),
        ("MULTI", {}),
        ("MULTI", {"options": [option(f"o{i}", f"{i}", i < 2) for i in range(9)]}),
        ("TRUE_FALSE", {"options": [*YES_NO, option("c", "Có thể")]}),
        ("FILL", {"options": []}),
        ("FILL", {"options": [], "acceptedAnswers": ["  "]}),
        ("FILL", {"acceptedAnswers": ["IT"]}),
        ("SHORT_TEXT", {}),
    ],
)
def test_refuses_questions_that_cannot_be_graded(
    teach: World, course: uuid.UUID, type_: str, body: Item
) -> None:
    """No right option, one right option for MULTI, no accepted answer, more than 8 options."""
    sent = question(type_, content=content(**body))
    refused(teach.client.post(f"/courses/{course}/questions", json=sent), 400, "VALIDATION_FAILED")
    assert scalar(teach, "SELECT count(*) FROM bank.questions") == 0


def test_refuses_topics_of_another_course(teach: World, course: uuid.UUID) -> None:
    other = add_topic(teach, teaches(teach, teach.course("Khác")), "Phishing")
    sent = question(topicIds=[other])
    refused(teach.client.post(f"/courses/{course}/questions", json=sent), 400, "VALIDATION_FAILED")
    assert scalar(teach, "SELECT count(*) FROM bank.questions") == 0


def test_editing_the_content_makes_a_new_version(teach: World) -> None:
    """An attempt already made keeps the version it was given; a stale If-Match answers 412."""
    qw = QuizWorld(teach)
    teaches(teach, qw.course)
    asked = create(teach, qw.course, approve=True)
    qw.fixed(uuid.UUID(asked["id"]))
    sign_in(teach, EMAIL)
    attempt = qw.start()
    sign_in(teach, TEACHER)

    tag = teach.client.get(f"/questions/{asked['id']}").headers["ETag"]
    edited = content("Đề mới?", options=[option("a", "Có"), option("b", "Không", True)])
    body = ok(patch(teach, asked["id"], tag, content=edited))
    assert (body["versionNo"], body["content"]) == (2, edited)
    refused(patch(teach, asked["id"], tag, content=content("Nữa?")), 412, "PRECONDITION_FAILED")
    ok(patch(teach, asked["id"], content=edited))  # the same text is no new version
    versions = teach.get(f"/questions/{asked['id']}/versions")
    assert [(v["versionNo"], v["content"]["stem"]) for v in versions] == [
        (2, "Đề mới?"),
        (1, "Có nên bấm link lạ?"),
    ]
    assert versions[0]["createdByName"] == "Trần Giảng Viên"

    sign_in(teach, EMAIL)
    [given] = teach.get(f"/quiz-attempts/{attempt['id']}")["questions"]
    assert given["question"]["stem"] == "Có nên bấm link lạ?"
    qw.save(attempt, 1, {"response": {"selectedKeys": ["A"]}})
    assert qw.submit(attempt)["attempt"]["score"] == 1  # right in the version they had
    [given] = qw.start()["questions"]
    assert given["question"]["stem"] == "Đề mới?"


def test_editing_the_classification_keeps_the_version(teach: World, course: uuid.UUID) -> None:
    """Usage, difficulty and topics; the type never changes."""
    one, two = add_topic(teach, course, "Một"), add_topic(teach, course, "Hai")
    asked = create(teach, course, topicIds=[one])["id"]
    body = ok(patch(teach, asked, usage="BOTH", difficulty="HARD", topicIds=[two]))
    assert (body["usage"], body["difficulty"], body["versionNo"]) == ("BOTH", "HARD", 1)
    assert [t["id"] for t in body["topics"]] == [two]
    assert body["content"] == content()
    assert ok(patch(teach, asked, topicIds=[]))["topics"] == []
    assert scalar(teach, "SELECT count(*) FROM bank.question_versions") == 1

    refused(patch(teach, asked, type="MULTI"), 400, "VALIDATION_FAILED")
    refused(patch(teach, asked, usage=None), 400, "VALIDATION_FAILED")
    fits_another_type = content(options=[], acceptedAnswers=["Có"])
    refused(patch(teach, asked, content=fits_another_type), 400, "VALIDATION_FAILED")


def test_draft_and_retired_questions_are_not_given_to_learners(teach: World) -> None:
    """Approving, retiring and bringing back."""
    qw = QuizWorld(teach)
    teaches(teach, qw.course)
    kept, asked = create(teach, qw.course, approve=True)["id"], create(teach, qw.course)["id"]
    qw.fixed(uuid.UUID(kept))
    qw.fixed(uuid.UUID(asked))

    def given() -> int:
        sign_in(teach, EMAIL)
        attempt = qw.start()
        qw.submit(attempt)
        sign_in(teach, TEACHER)
        return len(attempt["questions"])

    assert given() == 1
    assert set_status(teach, asked, "APPROVED")["status"] == "APPROVED"
    assert given() == 2
    set_status(teach, asked, "RETIRED")
    assert scalar(teach, "SELECT retired_at IS NOT NULL FROM bank.questions WHERE id = :q", q=asked)
    assert given() == 1
    set_status(teach, asked, "APPROVED")
    assert scalar(teach, "SELECT retired_at IS NULL FROM bank.questions WHERE id = :q", q=asked)
    assert given() == 2
    set_status(teach, asked, "DRAFT")
    assert given() == 1
    assert scalar(teach, "SELECT count(*) FROM ops.audit_logs WHERE action='question.status'") == 4
    rejected = teach.client.put(f"/questions/{asked}/status", json={"status": "REJECTED"})
    refused(rejected, 400, "VALIDATION_FAILED")

    # One that could not be graded, from before these rules, is not let through.
    broken = qw.question("MULTI", "Hỏng", options=[("A", True), ("B", False)], status="DRAFT")
    res = teach.client.put(f"/questions/{broken}/status", json={"status": "APPROVED"})
    refused(res, 409, "QUESTION_INCOMPLETE")


def test_detail_tells_where_it_is_used_and_how_it_is_answered(teach: World) -> None:
    """Quiz slots, in-video questions and exams; number of answers and share of right ones."""
    qw = QuizWorld(teach)
    teaches(teach, qw.course)
    asked = uuid.UUID(create(teach, qw.course, approve=True)["id"])
    qw.fixed(asked)
    teach.execute("UPDATE content.lessons SET type = 'VIDEO' WHERE id = :l", l=qw.other)
    teach.insert(
        "content.video_checkpoints",
        lesson_id=qw.other,
        at_ms=1000,
        question_id=asked,
        created_by=teach.instructor,
    )
    final = exam(teach, "Cuối khóa", course_id=qw.course)
    teach.execute(
        "INSERT INTO exam.exam_questions (exam_id, question_id, position, points)"
        " VALUES (:e, :q, 1, 1)",
        e=final,
        q=asked,
    )
    [draft_only] = teach.lessons(teaches(teach, teach.course("Khác")), "PUBLISHED")
    # Waiting in the draft of a lesson of the course.
    [waiting] = [
        teach.insert(
            "content.lessons",
            course_id=qw.course,
            module_id=scalar(
                teach, "SELECT module_id FROM content.lessons WHERE id = :l", l=qw.lesson
            ),
            title="Bài nháp",
            type="VIDEO",
            position=9,
            draft_checkpoints=json.dumps([{"question_id": str(asked)}]),
        )
    ]
    sign_in(teach, EMAIL)
    for keys in (["A"], ["A"], ["B"], []):
        attempt = qw.start()
        qw.save(attempt, 1, {"response": {"selectedKeys": keys}})
        qw.submit(attempt)
    sign_in(teach, TEACHER)

    body = teach.get(f"/questions/{asked}")
    assert {(u["kind"], u["id"]) for u in body["uses"]} == {
        ("QUIZ", str(qw.lesson)),
        ("VIDEO", str(qw.other)),
        ("VIDEO", str(waiting)),
        ("EXAM", str(final)),
    }
    assert str(draft_only) not in {u["id"] for u in body["uses"]}
    # The blank one is not an answer.
    assert (body["answerCount"], body["correctPct"]) == (3, 66.7)
    [row] = teach.get(f"/courses/{qw.course}/questions")["items"]
    assert (row["answerCount"], row["correctPct"]) == (3, 66.7)


ROWS: list[Item] = [
    {
        "row": 2,
        "type": "1 đáp án",
        "stem": "Nên làm gì?",
        "options": ["Bấm link", "Báo IT", "", ""],
        "answer": "b",
        "explanation": "Vì thế.",
        "topic": "phishing",
        "difficulty": "Dễ",
        "usage": "Cả hai",
    },
    {
        "row": 3,
        "type": "NHIỀU ĐÁP ÁN",
        "stem": "Dấu hiệu?",
        "options": ["Sai tên miền", "Logo đẹp", "Giục gấp"],
        "answer": "A, C",
    },
    {"row": 4, "type": "Đúng/Sai", "stem": "Dùng chung được?", "answer": "Sai"},
    {"row": 5, "type": "Điền từ", "stem": "Báo ai?", "answer": "IT; Công nghệ thông tin"},
    {"row": 6, "type": "Tự luận ngắn", "stem": "Trình bày.", "usage": "Kỳ thi"},
    {"row": 7, "type": "Nhiều đáp án", "stem": "Gì?", "options": ["Một", "Hai"], "answer": "A"},
    {"row": 8, "type": "Đúng/Sai", "stem": "Gì?", "answer": "Sai", "topic": "Mạng xã hội"},
    {"row": 9, "type": "Sắp xếp thứ tự", "stem": "Gì?"},
    {"row": 10, "type": "1 đáp án", "stem": "", "options": ["Một", "Hai"], "answer": "A"},
    {"row": 11, "type": "1 đáp án", "stem": "Gì?", "options": ["Một", "Hai"], "answer": "D"},
    {"row": 12, "type": "Điền từ", "stem": "Gì?"},
    {"row": 13, "type": "Đúng/Sai", "stem": "Gì?", "answer": "Sai", "difficulty": "Rất khó"},
]
ERRORS = [
    (7, "answer", "NEEDS_TWO_RIGHT_OPTIONS", None),
    (8, "topic", "NOT_FOUND", "Mạng xã hội"),
    (9, "type", "UNKNOWN", "Sắp xếp thứ tự"),
    (10, "stem", "REQUIRED", None),
    (11, "answer", "NOT_AN_OPTION", "D"),
    (12, "answer", "ANSWER_REQUIRED", None),
    (13, "difficulty", "UNKNOWN", "Rất khó"),
]


def test_import_reports_errors_by_row_and_writes_nothing(teach: World, course: uuid.UUID) -> None:
    """The check before confirming."""
    add_topic(teach, course, "Phishing")
    body = ok(teach.client.post(f"/courses/{course}/question-imports/preview", json={"rows": ROWS}))
    assert (body["validCount"], body["errorCount"], body["createdCount"]) == (5, 7, 0)
    assert [(e["row"], e["field"], e["code"], e["value"]) for e in body["errors"]] == ERRORS
    assert scalar(teach, "SELECT count(*) FROM bank.questions") == 0
    for rows in ([], [{"row": 1}] * 501):
        res = teach.client.post(f"/courses/{course}/question-imports/preview", json={"rows": rows})
        refused(res, 400, "VALIDATION_FAILED")


def test_import_writes_the_valid_rows(teach: World, course: uuid.UUID) -> None:
    """source IMPORT, DRAFT unless asked to approve."""
    topic = add_topic(teach, course, "Phishing")
    body = ok(teach.client.post(f"/courses/{course}/question-imports", json={"rows": ROWS}))
    assert (body["validCount"], body["errorCount"], body["createdCount"]) == (5, 7, 5)
    rows = teach.get(f"/courses/{course}/questions")["items"]
    assert {(q["source"], q["status"]) for q in rows} == {("IMPORT", "DRAFT")}
    by_stem = {q["stem"]: teach.get(f"/questions/{q['id']}") for q in rows}
    single = by_stem["Nên làm gì?"]
    assert (single["difficulty"], single["usage"]) == ("EASY", "BOTH")
    assert [t["id"] for t in single["topics"]] == [topic]
    assert single["content"] == {
        "stem": "Nên làm gì?",
        "options": [option("o0", "Bấm link"), option("o1", "Báo IT", True)],
        "acceptedAnswers": [],
        "explanation": "Vì thế.",
    }
    multi = by_stem["Dấu hiệu?"]
    assert [o["isCorrect"] for o in multi["content"]["options"]] == [True, False, True]
    assert (multi["difficulty"], multi["usage"]) == ("MEDIUM", "PRACTICE")
    assert [(o["text"], o["isCorrect"]) for o in by_stem["Dùng chung được?"]["content"]["options"]]
    assert by_stem["Dùng chung được?"]["content"]["options"][1]["isCorrect"]
    assert by_stem["Báo ai?"]["content"]["acceptedAnswers"] == ["IT", "Công nghệ thông tin"]
    assert by_stem["Trình bày."]["usage"] == "EXAM"

    ok(
        teach.client.post(
            f"/courses/{course}/question-imports", json={"rows": ROWS[:1], "approve": True}
        )
    )
    counts = teach.get(f"/courses/{course}/questions")["counts"]
    assert (counts["approved"], counts["draft"]) == (1, 5)
