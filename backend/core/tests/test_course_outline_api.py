"""UC-16: the chapters and lessons of a course and the text of a lesson, against PostgreSQL."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from course_world import EMAIL, World
from sqlalchemy import text
from test_course_management_api import sign_in, teaches, with_role


@pytest.fixture
def teach(world: World) -> World:
    with_role(world, world.instructor, "INSTRUCTOR")
    sign_in(world, "gv@x.internal")
    return world


def ok(res: Any, status: int = 200) -> Any:
    assert res.status_code == status, res.text
    return res.json()


def refused(res: Any, status: int, code: str) -> Any:
    assert (res.status_code, res.json()["code"]) == (status, code), res.text
    return res.json()


def scalar(world: World, sql: str, **params: Any) -> Any:
    with world.engine.begin() as conn:
        return conn.execute(text(sql), params).scalar()


def outline(world: World, course: uuid.UUID) -> Any:
    return world.get(f"/authoring/courses/{course}/outline")


def shape(tree: Any) -> list[tuple[str, list[str]]]:
    return [(m["title"], [le["title"] for le in m["lessons"]]) for m in tree["modules"]]


def add_module(world: World, course: uuid.UUID, title: str) -> str:
    tree = ok(world.client.post(f"/courses/{course}/modules", json={"title": title}), 201)
    id_: str = tree["modules"][-1]["id"]
    return id_


def add_lesson(world: World, module: str, title: str, type_: str = "TEXT") -> str:
    body = {"title": title, "type": type_}
    id_: str = ok(world.client.post(f"/modules/{module}/lessons", json=body), 201)["id"]
    return id_


def patch(world: World, lesson: Any, **body: Any) -> Any:
    tag = world.client.get(f"/authoring/lessons/{lesson}").headers["ETag"]
    return world.client.patch(f"/lessons/{lesson}", json=body, headers={"If-Match": tag})


def order(world: World, course: uuid.UUID, *modules: tuple[str, list[str]]) -> Any:
    body = {"modules": [{"id": m, "lessonIds": ls} for m, ls in modules]}
    return world.client.put(f"/courses/{course}/outline", json=body)


def words(text_: str) -> dict[str, Any]:
    return {"type": "text", "text": text_}


def doc(*paragraphs: str) -> dict[str, Any]:
    return {
        "type": "doc",
        "content": [
            {"type": "paragraph", "attrs": {"id": f"p{i}"}, "content": [words(p)]}
            for i, p in enumerate(paragraphs)
        ],
    }


def study(world: World, lesson: uuid.UUID, enrollment: uuid.UUID, status: str) -> None:
    world.execute(
        "INSERT INTO learning.lesson_progress (user_id, lesson_id, enrollment_id, status) "
        "VALUES (:u, :l, :e, CAST(:s AS learning.progress_status))",
        u=world.learner,
        l=lesson,
        e=enrollment,
        s=status,
    )


# ---------- Building a course


def test_build_a_draft_course(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa", status="DRAFT"))
    assert outline(teach, course)["modules"] == []
    one, two = add_module(teach, course, "  Nhập môn "), add_module(teach, course, "Email")
    reading = add_lesson(teach, one, "Đọc")
    quiz = add_lesson(teach, one, "Hỏi", "QUIZ")
    video = add_lesson(teach, two, "Xem", "VIDEO")
    slides = add_lesson(teach, two, "Trình chiếu", "SLIDES")

    tree = outline(teach, course)
    assert shape(tree) == [("Nhập môn", ["Đọc", "Hỏi"]), ("Email", ["Xem", "Trình chiếu"])]
    lessons = [le for m in tree["modules"] for le in m["lessons"]]
    assert [le["contentState"] for le in lessons] == ["EMPTY", "NO_QUESTIONS", "EMPTY", "EMPTY"]
    assert all(le["isRequired"] and le["status"] == "DRAFT" for le in lessons)
    assert [le["questionCount"] for le in lessons] == [None, 0, 0, None]
    assert teach.get(f"/authoring/courses/{course}")["hasUnpublishedChanges"] is False
    assert teach.get(f"/authoring/lessons/{quiz}/preview")["quiz"]["questionCount"] == 0

    # A lesson to the other chapter, and the chapters the other way round.
    tree = ok(order(teach, course, (two, [slides, reading, video]), (one, [quiz])))
    assert shape(tree) == [("Email", ["Trình chiếu", "Đọc", "Xem"]), ("Nhập môn", ["Hỏi"])]
    assert teach.get(f"/authoring/lessons/{reading}")["moduleId"] == two

    ok(teach.client.patch(f"/modules/{two}", json={"title": "Thư"}))
    tree = ok(teach.client.delete(f"/modules/{one}"))
    assert shape(tree) == [("Thư", ["Trình chiếu", "Đọc", "Xem"])]
    assert tree["archivedLessons"] == []
    assert teach.client.get(f"/authoring/lessons/{quiz}").status_code == 404
    refused(teach.client.patch(f"/modules/{one}", json={"title": "A"}), 404, "NOT_FOUND")


def test_bad_titles(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa", status="DRAFT"))
    for title in ("  ", "x" * 251, "a\x00b", "\ud800"):
        res = teach.client.post(
            f"/courses/{course}/modules",
            content=json.dumps({"title": title}),
            headers={"Content-Type": "application/json"},
        )
        refused(res, 400, "VALIDATION_FAILED")


def test_only_who_manages_the_course(teach: World) -> None:
    course = teach.course("Của người khác")
    lesson = teach.lessons(course, "PUBLISHED")[0]
    module = scalar(teach, "SELECT module_id FROM content.lessons")
    client = teach.client
    for res in (
        client.get(f"/authoring/courses/{course}/outline"),
        client.post(f"/courses/{course}/modules", json={"title": "A"}),
        client.put(f"/courses/{course}/outline", json={"modules": []}),
        client.patch(f"/modules/{module}", json={"title": "A"}),
        client.delete(f"/modules/{module}"),
        client.post(f"/modules/{module}/lessons", json={"title": "A", "type": "TEXT"}),
        client.get(f"/authoring/lessons/{lesson}"),
        client.patch(f"/lessons/{lesson}", json={"title": "A"}, headers={"If-Match": '"x"'}),
        client.delete(f"/lessons/{lesson}"),
        client.post(f"/lessons/{lesson}/restore"),
    ):
        refused(res, 404, "NOT_FOUND")
    sign_in(teach, EMAIL)
    assert client.get(f"/authoring/courses/{course}/outline").status_code == 403


def test_order_must_name_everything_once(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa", status="DRAFT"))
    module = add_module(teach, course, "M")
    a, b = add_lesson(teach, module, "A"), add_lesson(teach, module, "B")
    for modules in ([(module, [a])], [(module, [a, a])], [(module, [a, b, a])], []):
        refused(order(teach, course, *modules), 409, "OUTLINE_CHANGED")
    refused(order(teach, course, (module, [a]), (module, [b])), 409, "OUTLINE_CHANGED")


# ---------- Prerequisites


def test_prerequisite_comes_before(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa", status="DRAFT"))
    module = add_module(teach, course, "M")
    a, b, c = (add_lesson(teach, module, t) for t in "ABC")
    ok(patch(teach, b, prerequisiteLessonId=a))
    for needed in (b, c, str(uuid.uuid4())):
        problem = refused(patch(teach, b, prerequisiteLessonId=needed), 400, "VALIDATION_FAILED")
        assert problem["errors"][0]["field"] == "prerequisiteLessonId"

    problem = refused(order(teach, course, (module, [b, a, c])), 409, "PREREQUISITE_ORDER")
    assert (problem["lessonTitle"], problem["prerequisiteTitle"]) == ("B", "A")
    ok(order(teach, course, (module, [a, c, b])))

    tree = ok(teach.client.delete(f"/lessons/{a}"))
    assert [le["prerequisiteLessonId"] for le in tree["modules"][0]["lessons"]] == [None, None]
    ok(patch(teach, b, prerequisiteLessonId=c))
    assert ok(patch(teach, b, prerequisiteLessonId=None))["prerequisiteLessonId"] is None


# ---------- The text


def test_text_has_a_draft(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa"))
    lesson = teach.lessons(course, "PUBLISHED")[0]
    published = teach.insert(
        "content.lesson_revisions",
        lesson_id=lesson,
        revision_no=1,
        body=json.dumps(doc("cũ")),
        body_text="cũ",
        created_by=teach.instructor,
        published_at="2026-11-01T00:00:00Z",
    )
    teach.execute(
        "UPDATE content.lessons SET published_revision_id = :r, draft_revision_id = :r", r=published
    )
    assert outline(teach, course)["modules"][0]["lessons"][0]["hasUnpublishedChanges"] is False

    saved = ok(patch(teach, lesson, body=doc("mới", "hai"), title="Tên mới"))
    assert (saved["revisionNo"], saved["publishedRevisionNo"]) == (2, 1)
    row = outline(teach, course)["modules"][0]["lessons"][0]
    assert (row["title"], row["hasUnpublishedChanges"]) == ("Tên mới", True)
    assert row["contentState"] == "READY"
    assert teach.get(f"/authoring/courses/{course}")["hasUnpublishedChanges"] is True
    assert (
        scalar(teach, "SELECT body_text FROM content.lesson_revisions WHERE revision_no = 2")
        == "mới\nhai"
    )
    # The same text again makes no revision; the published one again leaves nothing to publish.
    assert ok(patch(teach, lesson, body=doc("mới", "hai")))["revisionNo"] == 2
    assert ok(patch(teach, lesson, body=doc("cũ")))["revisionNo"] == 1
    assert teach.get(f"/authoring/courses/{course}")["hasUnpublishedChanges"] is False
    assert ok(patch(teach, lesson, body=doc("ba")))["revisionNo"] == 3

    teach.enroll(course)
    sign_in(teach, EMAIL)
    seen = teach.get(f"/lessons/{lesson}")
    assert (seen["title"], seen["body"]["content"][0]["content"][0]["text"]) == ("Tên mới", "cũ")


def test_stale_save_is_refused(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa", status="DRAFT"))
    module = add_module(teach, course, "M")
    a, b = add_lesson(teach, module, "A"), add_lesson(teach, module, "B")
    tag = teach.client.get(f"/authoring/lessons/{a}").headers["ETag"]
    ok(order(teach, course, (module, [b, a])))  # moving it is not a change of the lesson
    res = teach.client.patch(f"/lessons/{a}", json={"title": "C"}, headers={"If-Match": tag})
    ok(res)
    assert res.headers["ETag"] == teach.client.get(f"/authoring/lessons/{a}").headers["ETag"]
    res = teach.client.patch(f"/lessons/{a}", json={"title": "D"}, headers={"If-Match": tag})
    refused(res, 412, "PRECONDITION_FAILED")


def test_body_is_cleaned(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa", status="DRAFT"))
    module = add_module(teach, course, "M")
    lesson = add_lesson(teach, module, "A")
    link = {"type": "link", "attrs": {"href": "javascript:alert(1)", "target": "_blank"}}
    body = {
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "attrs": {"id": "a", "onclick": "x"},
                "content": [{**words("x"), "marks": [link, {"type": "bold"}]}],
            },
            {"type": "heading", "attrs": {"id": "a", "level": 1}, "content": [words("x")]},
        ],
    }
    first, second = ok(patch(teach, lesson, body=body))["body"]["content"]
    assert first == {
        "type": "paragraph",
        "attrs": {"id": "a"},
        "content": [{**words("x"), "marks": [{"type": "bold"}]}],
    }
    assert second["attrs"]["level"] == 2 and second["attrs"]["id"] != "a"

    deep: dict[str, Any] = {"type": "paragraph"}
    for _ in range(40):
        deep = {"type": "blockquote", "content": [deep]}
    for bad in (
        {"type": "paragraph"},
        {"type": "doc", "content": [{"type": "iframe"}]},
        {"type": "doc", "content": [words("x")]},
        {"type": "doc", "content": "x"},
        {"type": "doc", "content": [deep]},
        doc("a\x00b"),
        doc("x" * 200_001),
    ):
        problem = refused(patch(teach, lesson, body=bad), 400, "VALIDATION_FAILED")
        assert problem["errors"][0]["field"] == "body"
    quiz = add_lesson(teach, module, "Q", "QUIZ")
    refused(patch(teach, quiz, body=doc("x")), 400, "VALIDATION_FAILED")
    refused(patch(teach, quiz, title=None), 400, "VALIDATION_FAILED")


# ---------- A course with learners


def test_archive_counts_progress_again(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa", issues_certificate=True))
    a, b = teach.lessons(course, "PUBLISHED", "PUBLISHED")
    enrollment = teach.enroll(course, progress_pct=50)
    study(teach, a, enrollment, "COMPLETED")
    study(teach, b, enrollment, "IN_PROGRESS")

    tree = ok(teach.client.delete(f"/lessons/{b}"))
    assert [le["title"] for le in tree["archivedLessons"]] == ["Bài 1"]
    assert scalar(teach, "SELECT status::text FROM learning.enrollments") == "COMPLETED"
    assert scalar(teach, "SELECT progress_pct FROM learning.enrollments") == 100
    assert scalar(teach, "SELECT count(*) FROM learning.certificates") == 1

    tree = ok(teach.client.post(f"/lessons/{b}/restore"))
    assert shape(tree) == [("M", ["Bài 0", "Bài 1"])]
    assert tree["archivedLessons"] == []
    assert tree["modules"][0]["lessons"][1]["status"] == "PUBLISHED"
    assert scalar(teach, "SELECT status::text FROM learning.enrollments") == "COMPLETED"
    refused(teach.client.post(f"/lessons/{b}/restore"), 404, "NOT_FOUND")


def test_optional_lesson_counts_no_more(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa"))
    a, b, c = teach.lessons(course, "PUBLISHED", "PUBLISHED", "PUBLISHED")
    enrollment = teach.enroll(course, progress_pct=33.33)
    study(teach, a, enrollment, "COMPLETED")
    ok(patch(teach, c, isRequired=False))
    assert scalar(teach, "SELECT progress_pct FROM learning.enrollments") == 50
    ok(patch(teach, c, isRequired=True))
    assert float(scalar(teach, "SELECT progress_pct FROM learning.enrollments")) == 33.33
    assert scalar(teach, "SELECT status::text FROM learning.enrollments") == "ACTIVE"
    # Nobody opened it: gone for good.
    assert ok(teach.client.delete(f"/lessons/{b}"))["archivedLessons"] == []
    refused(teach.client.post(f"/lessons/{b}/restore"), 404, "NOT_FOUND")


def test_chapter_with_studied_lesson_can_come_back(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa"))
    a, _ = teach.lessons(course, "PUBLISHED", "PUBLISHED")
    module = outline(teach, course)["modules"][0]["id"]
    study(teach, a, teach.enroll(course), "IN_PROGRESS")
    other = add_module(teach, course, "Khác")

    tree = ok(teach.client.delete(f"/modules/{module}"))
    assert shape(tree) == [("Khác", [])]
    assert [le["title"] for le in tree["archivedLessons"]] == ["Bài 0"]
    tree = ok(teach.client.post(f"/lessons/{a}/restore"))
    assert shape(tree) == [("Khác", []), ("M", ["Bài 0"])]
    assert other == tree["modules"][0]["id"]
    sign_in(teach, EMAIL)
    seen = teach.get("/course-slugs/khoa-1")
    assert [le["id"] for m in seen["modules"] for le in m["lessons"]] == [str(a)]


def test_published_lesson_stays_visible_in_a_new_chapter(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa"))
    a, b = teach.lessons(course, "PUBLISHED", "PUBLISHED")
    old = outline(teach, course)["modules"][0]["id"]
    new = add_module(teach, course, "Mới")
    draft = add_lesson(teach, new, "Nháp")
    ok(order(teach, course, (old, [str(a)]), (new, [str(b), draft])))
    sign_in(teach, EMAIL)
    assert shape(teach.get("/course-slugs/khoa-1")) == [("M", ["Bài 0"]), ("Mới", ["Bài 1"])]
