"""The question bank of an exam (22/12/2026): an exam of a course shares its course's bank, an
exam without a course has its own, for exams only."""

from __future__ import annotations

import importlib.util
import uuid
from pathlib import Path
from types import ModuleType
from typing import Any

from course_world import World
from test_course_management_api import sign_in, teaches, with_role
from test_course_outline_api import ok, refused, scalar
from test_course_outline_api import teach as teach
from test_exam_attempt_api import ExamWorld
from test_exam_list_api import exam
from test_question_bank_api import ROWS, question

Item = dict[str, Any]


def draft(world: World, **values: Any) -> uuid.UUID:
    return exam(world, "Sát hạch", status="DRAFT", assigned=False, **values)


def add(world: World, exam_id: Any, **values: Any) -> Item:
    result: Item = ok(
        world.client.post(f"/exams/{exam_id}/bank/questions", json=question(**values)), 201
    )
    return result


def add_topic(world: World, exam_id: Any, name: str) -> str:
    res = world.client.post(f"/exams/{exam_id}/bank/topics", json={"name": name})
    id_: str = ok(res, 201)["id"]
    return id_


def test_an_exam_of_a_course_shares_its_course_bank(teach: World) -> None:
    course = teaches(teach, teach.course("An toàn thông tin"))
    id_ = draft(teach, course_id=course)
    made = add(teach, id_)
    # Written in the course's bank, as it was asked: the course can use it too.
    assert (made["courseId"], made["examId"], made["usage"]) == (str(course), None, "PRACTICE")
    assert [q["id"] for q in teach.get(f"/courses/{course}/questions")["items"]] == [made["id"]]
    assert [q["id"] for q in teach.get(f"/exams/{id_}/bank/questions")["items"]] == [made["id"]]
    topic = add_topic(teach, id_, "Phishing")
    assert [t["id"] for t in teach.get(f"/courses/{course}/topics")] == [topic]
    # Its name is checked against the course's topics.
    refused(
        teach.client.post(f"/courses/{course}/topics", json={"name": "phishing"}),
        409,
        "TOPIC_NAME_TAKEN",
    )


def test_an_exam_without_a_course_has_its_own_bank(teach: World) -> None:
    course = teaches(teach, teach.course("An toàn thông tin"))
    in_course = ok(teach.client.post(f"/courses/{course}/questions", json=question()), 201)
    id_ = draft(teach)
    topic = add_topic(teach, id_, "Nội quy")
    made = add(teach, id_, usage="PRACTICE", topicIds=[topic], approve=True)
    # For exams, whatever was asked.
    assert (made["courseId"], made["examId"], made["usage"]) == (None, str(id_), "EXAM")
    tag = teach.client.get(f"/questions/{made['id']}").headers["ETag"]
    after = ok(
        teach.client.patch(
            f"/questions/{made['id']}", json={"usage": "BOTH"}, headers={"If-Match": tag}
        )
    )
    assert after["usage"] == "EXAM"

    # The two banks never meet.
    assert [q["id"] for q in teach.get(f"/exams/{id_}/bank/questions")["items"]] == [made["id"]]
    assert [q["id"] for q in teach.get(f"/courses/{course}/questions")["items"]] == [
        in_course["id"]
    ]
    assert [t["id"] for t in teach.get(f"/exams/{id_}/bank/topics")] == [topic]
    assert teach.get(f"/courses/{course}/topics") == []
    res = teach.client.post(
        f"/courses/{course}/questions", json=question(topicIds=[topic], approve=True)
    )
    refused(res, 400, "VALIDATION_FAILED")
    sources = teach.get(f"/exams/{id_}/question-sources")["items"]
    assert [(s["id"], s["easy"]) for s in sources] == [(topic, 1)]

    # The same topic name may be used in another bank.
    ok(teach.client.post(f"/courses/{course}/topics", json={"name": "Nội quy"}), 201)
    refused(
        teach.client.post(f"/exams/{id_}/bank/topics", json={"name": "noi quy"}),
        409,
        "TOPIC_NAME_TAKEN",
    )


def test_importing_into_an_exam_bank(teach: World) -> None:
    id_ = draft(teach)
    add_topic(teach, id_, "Phishing")
    checked = ok(
        teach.client.post(f"/exams/{id_}/bank/question-imports/preview", json={"rows": ROWS})
    )
    assert (checked["validCount"], checked["createdCount"]) == (5, 0)
    body = ok(teach.client.post(f"/exams/{id_}/bank/question-imports", json={"rows": ROWS}))
    assert body["createdCount"] == 5
    rows = teach.get(f"/exams/{id_}/bank/questions")["items"]
    assert {(q["source"], q["usage"]) for q in rows} == {("IMPORT", "EXAM")}


def test_only_who_manages_the_exam_reaches_its_bank(teach: World) -> None:
    id_ = draft(teach)
    made = add(teach, id_)
    topic = add_topic(teach, id_, "Phishing")
    with_role(teach, teach.user("gv2@x.internal", "Lê Giảng Viên"), "INSTRUCTOR")
    sign_in(teach, "gv2@x.internal")
    for method, path, body in [
        ("GET", f"/exams/{id_}/bank/questions", None),
        ("POST", f"/exams/{id_}/bank/questions", question()),
        ("GET", f"/exams/{id_}/bank/topics", None),
        ("POST", f"/exams/{id_}/bank/topics", {"name": "Khác"}),
        ("POST", f"/exams/{id_}/bank/question-imports/preview", {"rows": [{"row": 1}]}),
        ("GET", f"/questions/{made['id']}", None),
        ("PUT", f"/questions/{made['id']}/status", {"status": "APPROVED"}),
        ("PATCH", f"/topics/{topic}", {"name": "Khác"}),
        ("DELETE", f"/topics/{topic}", None),
    ]:
        res = teach.client.request(method, path, json=body)
        assert res.status_code == 404, (method, path, res.text)
    with_role(teach, teach.user("qt@x.internal", "Quản Trị"), "ADMIN")
    sign_in(teach, "qt@x.internal")
    assert len(teach.get(f"/exams/{id_}/bank/questions")["items"]) == 1


def test_deleting_a_draft_exam_deletes_its_bank(teach: World) -> None:
    id_ = draft(teach)
    topic = add_topic(teach, id_, "Phishing")
    made = add(teach, id_, topicIds=[topic], approve=True)
    tag = teach.client.get(f"/questions/{made['id']}").headers["ETag"]
    edited = {**question()["content"], "stem": "Câu đã sửa"}
    ok(
        teach.client.patch(
            f"/questions/{made['id']}", json={"content": edited}, headers={"If-Match": tag}
        )
    )
    res = teach.client.put(
        f"/exams/{id_}/questions",
        json={"fixed": [{"questionId": made["id"], "points": 1}], "rules": []},
        headers={"If-Match": teach.client.get(f"/authoring/exams/{id_}").headers["ETag"]},
    )
    ok(res)
    assert teach.client.delete(f"/exams/{id_}").status_code == 204
    for table in ("bank.questions", "bank.question_versions", "content.topics"):
        assert scalar(teach, f"SELECT count(*) FROM {table}") == 0, table


def _migration() -> ModuleType:
    path = next((Path(__file__).parents[2] / "db" / "versions").glob("*_exam_question_banks.py"))
    spec = importlib.util.spec_from_file_location("exam_question_banks", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_migration_copies_a_standalone_paper_into_the_exam_bank(teach: World) -> None:
    """What an exam without a course took from course banks becomes its own."""
    world = ExamWorld(teach)  # an exam of a course, whose bank is used below
    other = teach.course("Khóa khác")
    teach.insert("content.topics", course_id=other, name="phishing", created_by=teach.instructor)
    fixed = world.question("SINGLE", "Cố định", options=[("A", True), ("B", False)], topic=True)
    drawn = world.question("TRUE_FALSE", "Rút", options=[("Đúng", True)], topic=True)
    world.question("TRUE_FALSE", "Nháp", options=[("Đúng", True)], topic=True, status="DRAFT")
    world.question("TRUE_FALSE", "Không thuộc topic", options=[("Đúng", True)])
    alone = draft(teach)
    world.id = alone
    world.fixed(fixed, points=2)
    world.rule(1)
    # A second topic of the same name, from the other course.
    other_topic = scalar(teach, "SELECT id FROM content.topics WHERE course_id = :c", c=other)
    teach.execute("INSERT INTO bank.question_topics VALUES (:q, :t)", q=drawn, t=other_topic)

    with teach.engine.begin() as conn:
        _migration()._copy_paper(conn, alone)

    sign_in(teach, "gv@x.internal")
    view = teach.get(f"/authoring/exams/{alone}")
    own = {q["id"]: q for q in teach.get(f"/exams/{alone}/bank/questions")["items"]}
    assert {q["stem"]: q["usage"] for q in own.values()} == {"Cố định": "EXAM", "Rút": "EXAM"}
    assert view["fixed"][0]["questionId"] in own
    assert view["fixed"][0]["questionId"] != str(fixed)
    assert (view["fixed"][0]["points"], view["fixed"][0]["usable"]) == (2, True)
    topics = {t["name"]: t for t in teach.get(f"/exams/{alone}/bank/topics")}
    assert set(topics) == {"Phishing", "phishing (Khóa khác)"}
    rule = view["rules"][0]
    assert (rule["topicId"], rule["available"], rule["missing"]) == (
        topics["Phishing"]["id"],
        1,
        0,
    )
    assert view["issues"] == [{"code": "NO_CANDIDATES", "field": "assignees"}]
    # The course's bank is as it was.
    assert scalar(teach, "SELECT count(*) FROM bank.questions WHERE course_id IS NOT NULL") == 4
