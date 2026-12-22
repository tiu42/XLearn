"""UC-15: duplicating a course, changing its instructors and previewing its lessons, against
PostgreSQL."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from course_world import World
from sqlalchemy import text
from test_course_management_api import sign_in, teaches, with_role
from test_quiz_attempt_api import QuizWorld
from test_slide_lesson_api import give_deck, slide_lesson
from test_video_lesson_api import MINUTE, give_video, video_lesson


@pytest.fixture
def teach(world: World) -> World:
    with_role(world, world.instructor, "TRAINING_MANAGER")
    sign_in(world, "gv@x.internal")
    return world


def rows(world: World, sql: str, **params: Any) -> list[Any]:
    with world.engine.begin() as conn:
        return list(conn.execute(text(sql), params).mappings())


def revision(world: World, lesson: uuid.UUID, words: str, *, no: int, published: bool) -> None:
    id_ = world.insert(
        "content.lesson_revisions",
        lesson_id=lesson,
        revision_no=no,
        body=json.dumps({"type": "doc", "words": words}),
        created_by=world.instructor,
        published_at="2026-11-01T00:00:00Z" if published else None,
    )
    column = "published_revision_id" if published else "draft_revision_id"
    world.execute(f"UPDATE content.lessons SET {column} = :r WHERE id = :l", r=id_, l=lesson)


# ---------- Duplicating


def duplicate(world: World, course: uuid.UUID, **body: Any) -> Any:
    return world.client.post(f"/courses/{course}/duplicate", json={"title": "Bản sao", **body})


def source_course(world: World) -> QuizWorld:
    """Text, quiz, archived, video and slide lessons, with questions and one learner."""
    quiz = QuizWorld(world, opens_at="2026-01-01T00:00:00Z", pass_score=9, max_attempts=3)
    teaches(world, quiz.course)
    quiz.standard()
    quiz.fixed(quiz.question("SINGLE", "Bỏ rồi", options=[("a", True)], status="RETIRED"), 5)
    quiz.question("SINGLE", "Theo chủ đề", options=[("a", True), ("b", False)], topic=True)
    quiz.random(2)
    revision(world, quiz.other, "đã xuất bản", no=1, published=True)
    revision(world, quiz.other, "nháp", no=2, published=False)
    world.execute(
        "UPDATE content.lessons SET prerequisite_lesson_id = :o WHERE id = :l",
        o=quiz.other,
        l=quiz.lesson,
    )
    module = rows(world, "SELECT module_id FROM content.lessons LIMIT 1")[0]["module_id"]

    def lesson(title: str, type_: str, position: int, status: str) -> uuid.UUID:
        return world.insert(
            "content.lessons",
            course_id=quiz.course,
            module_id=module,
            title=title,
            type=type_,
            position=position,
            status=status,
        )

    lesson("Cũ", "TEXT", 2, "ARCHIVED")
    video = lesson("Video", "VIDEO", 3, "PUBLISHED")
    give_video(world, video, 8 * MINUTE)
    world.insert(
        "content.video_checkpoints",
        lesson_id=video,
        at_ms=MINUTE,
        question_id=quiz.question("SINGLE", "Mốc", options=[("a", True), ("b", False)]),
        created_by=world.instructor,
    )
    slides = lesson("Slide", "SLIDES", 4, "DRAFT")
    give_deck(world, slides, 2, version=1, status="SUPERSEDED")
    give_deck(world, slides, 3, version=2, status="DRAFT")
    return quiz


def test_duplicate_with_questions(teach: World) -> None:
    source = source_course(teach).course
    row = teach.get("/authoring/courses")["items"][0]
    assert row["approvedQuestionCount"] == 6

    res = duplicate(teach, source, title="  Khóa 2027 ", includeQuestionBank=True)
    assert res.status_code == 201, res.text
    copy = res.json()
    assert (copy["title"], copy["slug"], copy["status"]) == ("Khóa 2027", "khoa-2027", "DRAFT")
    assert copy["code"] == "K0001"
    assert (copy["learnerCount"], copy["canDelete"]) == (0, True)
    assert copy["approvedQuestionCount"] == 6
    assert [(i["fullName"], i["isOwner"]) for i in copy["instructors"]] == [
        ("Trần Giảng Viên", True)
    ]
    assert (
        teach.client.get(f"/authoring/courses/{copy['id']}").headers["ETag"]
        == (res.headers["ETag"])
    )

    lessons = {
        r["title"]: r
        for r in rows(teach, "SELECT * FROM content.lessons WHERE course_id = :c", c=copy["id"])
    }
    assert set(lessons) == {"Bài 0", "Bài 1", "Video", "Slide"}
    assert {r["status"] for r in lessons.values()} == {"DRAFT"}
    assert lessons["Bài 1"]["prerequisite_lesson_id"] == lessons["Bài 0"]["id"]
    # The published text, as the first draft of the new lesson.
    body = rows(
        teach,
        "SELECT r.* FROM content.lesson_revisions r JOIN content.lessons l "
        "ON l.draft_revision_id = r.id WHERE l.id = :l",
        l=lessons["Bài 0"]["id"],
    )[0]
    assert (body["body"]["words"], body["revision_no"]) == ("đã xuất bản", 1)
    assert body["published_at"] is None

    quiz = rows(
        teach, "SELECT * FROM content.quizzes WHERE lesson_id = :l", l=lessons["Bài 1"]["id"]
    )[0]
    assert (quiz["opens_at"], quiz["max_attempts"], quiz["pass_score"]) == (None, 3, 9)
    slots = rows(
        teach,
        "SELECT s.position, s.kind, q.course_id AS q, t.course_id AS t FROM content.quiz_slots s "
        "LEFT JOIN bank.questions q ON q.id = s.question_id "
        "LEFT JOIN content.topics t ON t.id = s.topic_id "
        "WHERE s.lesson_id = :l ORDER BY s.position",
        l=lessons["Bài 1"]["id"],
    )
    # The retired question is gone and the numbers close up; nothing points at the source.
    assert [(s["position"], s["kind"]) for s in slots] == [
        *((n, "QUESTION") for n in range(1, 5)),
        (5, "RANDOM"),
    ]
    assert {str(s["q"] or s["t"]) for s in slots} == {copy["id"]}
    versions = rows(
        teach,
        "SELECT v.version_no FROM bank.questions q JOIN bank.question_versions v "
        "ON v.id = q.current_version_id AND v.question_id = q.id WHERE q.course_id = :c",
        c=copy["id"],
    )
    assert [v["version_no"] for v in versions] == [1] * 6

    video = teach.get(f"/authoring/lessons/{lessons['Video']['id']}/preview")["lesson"]["video"]
    assert [m["atMs"] for m in video["checkpoints"]] == [MINUTE]
    slides = teach.get(f"/authoring/lessons/{lessons['Slide']['id']}/preview")["slides"]
    assert len(slides) == 3  # the latest draft
    assert not rows(teach, "SELECT id FROM learning.enrollments WHERE course_id = :c", c=copy["id"])


def test_duplicate_without_questions(teach: World) -> None:
    source = source_course(teach).course
    copy = duplicate(teach, source).json()
    assert copy["approvedQuestionCount"] == 0
    found = rows(
        teach,
        "SELECT s.kind, z.pass_score FROM content.quizzes z "
        "JOIN content.lessons l ON l.id = z.lesson_id "
        "JOIN content.quiz_slots s ON s.lesson_id = l.id WHERE l.course_id = :c",
        c=copy["id"],
    )
    assert [(r["kind"], r["pass_score"]) for r in found] == [("RANDOM", 2)]  # still reachable
    assert not rows(
        teach,
        "SELECT v.id FROM content.video_checkpoints v JOIN content.lessons l "
        "ON l.id = v.lesson_id WHERE l.course_id = :c",
        c=copy["id"],
    )


def test_duplicate_drops_the_exam_rule(teach: World) -> None:
    course = teaches(teach, teach.course("A", departments=(teach.sales,)))
    exam = teach.insert(
        "exam.exams",
        course_id=course,
        title="Thi",
        duration_minutes=30,
        pass_score_pct=50,
        created_by=teach.instructor,
    )
    teach.execute(
        "UPDATE content.courses SET completion_rule = 'PASS_EXAM', final_exam_id = :e, "
        "issues_certificate = true, certificate_validity_months = 12 WHERE id = :c",
        e=exam,
        c=course,
    )
    copy = duplicate(teach, course).json()
    assert (copy["completionRule"], copy["finalExamId"]) == ("ALL_LESSONS", None)
    assert (copy["issuesCertificate"], copy["certificateValidityMonths"]) == (True, 12)
    assert (copy["selfEnrollScope"], copy["departmentIds"]) == ("DEPARTMENTS", [str(teach.sales)])
    assert copy["exams"] == []


def test_duplicate_is_for_training_managers(teach: World) -> None:
    """From any course they may see (22/12/2026); an instructor does not copy courses."""
    other = duplicate(teach, teach.course("Của người khác"))
    assert other.status_code == 201
    assert other.json()["myRole"] == "OWNER"
    mine = teaches(teach, teach.course("A"))
    assert duplicate(teach, mine, title="ab").status_code == 400
    invited = teach.user("gv2@x.internal", "Lê Hai")
    with_role(teach, invited, "INSTRUCTOR")
    teach.execute(
        "INSERT INTO content.course_instructors (course_id, user_id, is_owner, assigned_by) "
        "VALUES (:c, :u, false, :u)",
        c=mine,
        u=invited,
    )
    sign_in(teach, "gv2@x.internal")
    assert duplicate(teach, mine).status_code == 403
    sign_in(teach, "minh.anh@x.internal")
    assert duplicate(teach, mine).status_code == 403


# ---------- Instructors


def set_instructors(world: World, course: uuid.UUID, *people: uuid.UUID, etag: str = "") -> Any:
    """The first one owns the course."""
    etag = etag or world.client.get(f"/authoring/courses/{course}").headers["ETag"]
    body = {"instructors": [{"userId": str(p), "isOwner": i == 0} for i, p in enumerate(people)]}
    return world.client.put(f"/courses/{course}/instructors", json=body, headers={"If-Match": etag})


def test_change_instructors(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    second = teach.user("gv2@x.internal", "Lê Hai", department_id=teach.it)
    with_role(teach, second, "INSTRUCTOR")
    # Only a training manager can be handed the course.
    refused = set_instructors(teach, course, second, teach.instructor)
    assert refused.json()["errors"][0]["code"] == "NOT_TRAINING_MANAGER"
    with_role(teach, second, "TRAINING_MANAGER")

    res = set_instructors(teach, course, teach.instructor, second)
    assert res.status_code == 200, res.text
    assert [(i["fullName"], i["isOwner"]) for i in res.json()["instructors"]] == [
        ("Trần Giảng Viên", True),
        ("Lê Hai", False),
    ]
    assert res.json()["canManageInstructors"] is True
    assert res.json()["myRole"] == "OWNER"
    assert set_instructors(teach, course, second, etag='"cũ"'.encode().hex()).status_code == 412

    # Hands the course over, and may no longer change who teaches it.
    handed = set_instructors(teach, course, second, teach.instructor)
    assert handed.json()["canManageInstructors"] is False
    assert handed.json()["myRole"] == "INSTRUCTOR"
    refused = set_instructors(teach, course, teach.instructor)
    assert (refused.status_code, refused.json()["code"]) == (403, "NOT_COURSE_OWNER")

    # The new owner takes the other one off: the course is gone from their list.
    sign_in(teach, "gv2@x.internal")
    assert set_instructors(teach, course, second).status_code == 200
    sign_in(teach, "gv@x.internal")
    assert teach.client.get(f"/authoring/courses/{course}").status_code == 404
    logs = rows(teach, "SELECT before, after FROM ops.audit_logs ORDER BY created_at")
    assert [log["after"]["ownerId"] for log in logs] == [
        str(teach.instructor),
        str(second),
        str(second),
    ]


def test_instructor_rules(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    learner = set_instructors(teach, course, teach.instructor, teach.learner)
    assert learner.status_code == 400
    assert learner.json()["errors"][0]["code"] == "NOT_INSTRUCTOR"
    off = teach.user("nghi@x.internal", "Đã khóa", status="DISABLED")
    with_role(teach, off, "INSTRUCTOR")
    assert set_instructors(teach, course, off).status_code == 400
    assert set_instructors(teach, course).status_code == 400  # nobody
    assert set_instructors(teach, course, teach.instructor, teach.instructor).status_code == 400

    # An admin may, even without teaching the course.
    with_role(teach, teach.learner, "ADMIN")
    sign_in(teach, "minh.anh@x.internal")
    assert set_instructors(teach, course, teach.learner).status_code == 200


def test_find_instructors_and_department_sizes(teach: World) -> None:
    off = teach.user("nghi@x.internal", "Đã khóa", status="DISABLED", department_id=teach.it)
    with_role(teach, off, "INSTRUCTOR")
    assert [i["email"] for i in teach.get("/instructors")] == ["gv@x.internal"]
    assert teach.get("/instructors", q="minh") == []
    assert len(teach.get("/instructors", q="giang vien")) == 1
    sizes = {d["name"]: d["userCount"] for d in teach.get("/departments")}
    assert sizes == {"CNTT": 0, "Khối Kinh doanh": 0, "Kinh doanh Hà Nội": 1}


# ---------- Previewing a lesson


def test_preview_lessons(teach: World) -> None:
    quiz = source_course(teach)

    def preview(lesson: uuid.UUID) -> Any:
        return teach.get(f"/authoring/lessons/{lesson}/preview")

    words = preview(quiz.other)
    assert words["lesson"]["body"]["words"] == "nháp"
    assert (words["slides"], words["quiz"]) == ([], None)
    # Locked for learners, not here.
    settings = preview(quiz.lesson)["quiz"]
    assert (settings["questionCount"], settings["totalPoints"]) == (6, 17)
    assert (settings["passScore"], settings["maxAttempts"]) == (9, 3)
    [archived] = rows(teach, "SELECT id FROM content.lessons WHERE title = 'Cũ'")
    assert teach.client.get(f"/authoring/lessons/{archived['id']}/preview").status_code == 404
    assert not rows(teach, "SELECT * FROM learning.lesson_progress")


def test_preview_video_and_slides(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    video = video_lesson(teach, course)
    give_video(teach, video, 8 * MINUTE)
    seen = teach.get(f"/authoring/lessons/{video}/preview")["lesson"]["video"]
    assert (seen["allowSeekForward"], seen["maxPositionMs"]) == (True, 0)

    other = teaches(teach, teach.course("B"))
    slides = slide_lesson(teach, other)
    give_deck(teach, slides, 2)
    give_deck(teach, slides, 5, version=2, status="DRAFT")
    assert len(teach.get(f"/authoring/lessons/{slides}/preview")["slides"]) == 2


def test_preview_only_own_lessons(teach: World) -> None:
    """A training manager previews any course's lessons; an instructor only theirs."""
    [lesson] = teach.lessons(teach.course("Của người khác"), "PUBLISHED")
    path = f"/authoring/lessons/{lesson}/preview"
    assert teach.client.get(path).status_code == 200
    with_role(teach, teach.user("gv2@x.internal", "Lê Hai"), "INSTRUCTOR")
    sign_in(teach, "gv2@x.internal")
    assert teach.client.get(path).status_code == 404
    sign_in(teach, "minh.anh@x.internal")
    assert teach.client.get(path).status_code == 403
