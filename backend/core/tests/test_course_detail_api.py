"""UC-03 course detail and UC-04 self-enrolment against PostgreSQL."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from course_world import World
from sqlalchemy import text

from xlearn_core.common.due import today_in_vietnam


def detail(world: World, course_id: uuid.UUID) -> Any:
    return world.client.get(f"/course-slugs/{slug(world, course_id)}")


def slug(world: World, course_id: uuid.UUID) -> str:
    with world.engine.begin() as conn:
        return str(
            conn.scalar(text("SELECT slug FROM content.courses WHERE id = :i"), {"i": course_id})
        )


def enroll(world: World, course_id: uuid.UUID) -> Any:
    return world.client.post(f"/courses/{course_id}/enrollments")


def progress(world: World, enrollment: uuid.UUID, lesson: uuid.UUID, status: str) -> None:
    world.execute(
        "INSERT INTO learning.lesson_progress (user_id, lesson_id, enrollment_id, status) "
        "VALUES (:u, :l, :e, CAST(:s AS learning.progress_status))",
        u=world.learner,
        l=lesson,
        e=enrollment,
        s=status,
    )


def test_needs_login(world: World) -> None:
    course = world.course("A")
    world.client.headers.pop("Authorization")
    assert detail(world, course).status_code == 401
    assert enroll(world, course).status_code == 401


def test_not_joined(world: World) -> None:
    course = world.course(
        "Bảo mật",
        short_description="Ngắn",
        description="Dài",
        completion_rule="ALL_LESSONS_AND_EXAM",
        issues_certificate=True,
        certificate_validity_months=12,
    )
    world.execute(
        "INSERT INTO content.course_instructors (course_id, user_id, is_owner, assigned_by) "
        "VALUES (:c, :u, true, :u)",
        c=course,
        u=world.instructor,
    )
    world.execute(
        "UPDATE core.users SET department_id = :d WHERE id = :u", d=world.it, u=world.instructor
    )
    first, second, _ = world.lessons(course, "PUBLISHED", "PUBLISHED", "DRAFT")
    world.execute(
        "UPDATE content.lessons SET type = 'QUIZ', is_required = false, "
        "prerequisite_lesson_id = :p WHERE id = :i",
        p=first,
        i=second,
    )
    body = detail(world, course).json()
    assert body["enrollment"] is None
    assert body["canSelfEnroll"] is True
    assert (body["lessonCount"], body["quizCount"]) == (2, 1)
    assert body["completionRule"] == "ALL_LESSONS_AND_EXAM"
    assert (body["issuesCertificate"], body["certificateValidityMonths"]) == (True, 12)
    assert body["instructors"] == [
        {"id": str(world.instructor), "fullName": "Trần Giảng Viên", "departmentName": "CNTT"}
    ]
    [module] = body["modules"]
    assert [x["id"] for x in module["lessons"]] == [str(first), str(second)]
    assert module["lessons"][1] == {
        "id": str(second),
        "title": "Bài 1",
        "type": "QUIZ",
        "isRequired": False,
        "isDraft": False,
        "estimatedMinutes": None,
        "questionCount": 0,
        "progressStatus": None,
        "locked": True,
        "prerequisiteLessonId": str(first),
    }


def test_modules_and_lessons_in_order(world: World) -> None:
    course = world.course("A")
    modules = {
        position: world.insert(
            "content.modules", course_id=course, title=f"M{position}", position=position, status=st
        )
        for position, st in ((3, "PUBLISHED"), (1, "PUBLISHED"), (2, "DRAFT"), (4, "PUBLISHED"))
    }
    for m, position in ((3, 1), (1, 2), (1, 1), (2, 1)):  # module 4 stays empty
        world.insert(
            "content.lessons",
            course_id=course,
            module_id=modules[m],
            title=f"{m}.{position}",
            type="TEXT",
            position=position,
            status="PUBLISHED",
        )
    body = detail(world, course).json()
    assert [[x["title"] for x in m["lessons"]] for m in body["modules"]] == [
        ["1.1", "1.2"],
        ["3.1"],
    ]


def test_joined(world: World) -> None:
    course = world.course("A")
    a, b, c = world.lessons(course, "PUBLISHED", "PUBLISHED", "PUBLISHED")
    world.execute("UPDATE content.lessons SET prerequisite_lesson_id=:p WHERE id=:i", p=b, i=c)
    due = today_in_vietnam() + timedelta(days=3)
    e = world.enroll(course, type="ASSIGNED", progress_pct=33.33, due_date=due, last_lesson_id=b)
    progress(world, e, a, "COMPLETED")
    progress(world, e, b, "IN_PROGRESS")

    body = detail(world, course).json()
    lessons = body["modules"][0]["lessons"]
    assert [x["progressStatus"] for x in lessons] == ["COMPLETED", "IN_PROGRESS", "NOT_STARTED"]
    assert [x["locked"] for x in lessons] == [False, False, True]
    mine = body["enrollment"]
    assert mine["completedLessonCount"] == 1
    assert (mine["dueDate"], mine["dueState"]) == (due.isoformat(), "DUE_SOON")
    assert mine["resumeLessonId"] == str(b)
    assert body["canSelfEnroll"] is False

    # b finished: c opens and is next.
    world.execute("UPDATE learning.lesson_progress SET status='COMPLETED' WHERE lesson_id=:i", i=b)
    body = detail(world, course).json()
    assert body["modules"][0]["lessons"][2]["locked"] is False
    assert body["enrollment"]["resumeLessonId"] == str(c)

    # Everything finished: back to the first lesson.
    progress(world, e, c, "COMPLETED")
    assert detail(world, course).json()["enrollment"]["resumeLessonId"] == str(a)


def test_resume_goes_back_to_a_skipped_lesson(world: World) -> None:
    course = world.course("A")
    a, b = world.lessons(course, "PUBLISHED", "PUBLISHED")
    e = world.enroll(course, last_lesson_id=b)
    progress(world, e, b, "COMPLETED")
    assert detail(world, course).json()["enrollment"]["resumeLessonId"] == str(a)


def test_hidden_prerequisite_does_not_lock(world: World) -> None:
    course = world.course("A")
    hidden, shown = world.lessons(course, "ARCHIVED", "PUBLISHED")
    world.execute(
        "UPDATE content.lessons SET prerequisite_lesson_id=:p WHERE id=:i", p=hidden, i=shown
    )
    world.enroll(course)
    [lesson] = detail(world, course).json()["modules"][0]["lessons"]
    assert (lesson["locked"], lesson["prerequisiteLessonId"]) == (False, None)


def test_other_learners_progress_is_not_shown(world: World) -> None:
    course = world.course("A")
    [lesson] = world.lessons(course, "PUBLISHED")
    other = world.user("khac@x.internal", "Người Khác")
    e = world.enroll(course, user_id=other)
    world.execute(
        "INSERT INTO learning.lesson_progress (user_id, lesson_id, enrollment_id, status) "
        "VALUES (:u, :l, :e, 'COMPLETED')",
        u=other,
        l=lesson,
        e=e,
    )
    body = detail(world, course).json()
    assert body["enrollment"] is None
    assert body["modules"][0]["lessons"][0]["progressStatus"] is None


def test_removed(world: World) -> None:
    course = world.course("A", self_enroll_enabled=False)
    [lesson] = world.lessons(course, "PUBLISHED")
    e = world.enroll(course, status="REMOVED", removed_at="2026-12-10T03:00:00Z")
    progress(world, e, lesson, "COMPLETED")
    body = detail(world, course).json()
    assert body["enrollment"]["status"] == "REMOVED"
    assert body["enrollment"]["removedAt"].startswith("2026-12-10")
    assert body["enrollment"]["resumeLessonId"] is None
    assert body["enrollment"]["completedLessonCount"] == 0
    assert body["modules"][0]["lessons"][0]["progressStatus"] is None
    assert body["canSelfEnroll"] is False


@pytest.mark.parametrize(
    ("course_status", "self_enroll", "enrollment", "expected"),
    [
        ("PUBLISHED", False, None, 404),
        ("PUBLISHED", False, "ACTIVE", 200),
        ("ARCHIVED", True, None, 404),
        ("ARCHIVED", True, "ACTIVE", 200),
        ("ARCHIVED", True, "COMPLETED", 200),
        ("ARCHIVED", True, "REMOVED", 404),
        ("DRAFT", True, None, 404),
        ("DRAFT", True, "ACTIVE", 404),
    ],
)
def test_who_can_view(
    world: World, course_status: str, self_enroll: bool, enrollment: str | None, expected: int
) -> None:
    course = world.course("A", status=course_status, self_enroll_enabled=self_enroll)
    if enrollment:
        world.enroll(course, status=enrollment)
    assert detail(world, course).status_code == expected


def test_department_scope(world: World) -> None:
    mine = world.course("A", departments=(world.sales,))
    other = world.course("B", departments=(world.it,))
    assert detail(world, mine).status_code == 200
    assert detail(world, other).status_code == 404
    assert enroll(world, mine).status_code == 201
    res = enroll(world, other)
    assert (res.status_code, res.json()["code"]) == (403, "SELF_ENROLL_NOT_ALLOWED")


@pytest.mark.parametrize("slug", ["khong-co", "a%00b"])
def test_unknown_slug(world: World, slug: str) -> None:
    res = world.client.get(f"/course-slugs/{slug}")
    assert (res.status_code, res.json()["code"]) == (404, "NOT_FOUND")


def test_enroll(world: World) -> None:
    course = world.course("A")
    res = enroll(world, course)
    assert res.status_code == 201
    body = res.json()
    assert (body["type"], body["status"], body["progressPct"]) == ("SELF", "ACTIVE", 0)
    assert (body["courseId"], body["dueDate"]) == (str(course), None)
    assert world.mine() == ["A"]
    assert detail(world, course).json()["enrollment"]["id"] == body["id"]

    again = enroll(world, course)
    assert (again.status_code, again.json()["id"]) == (200, body["id"])


def test_enroll_keeps_an_assigned_enrollment(world: World) -> None:
    course = world.course("A", self_enroll_enabled=False)
    world.enroll(course, type="ASSIGNED")
    res = enroll(world, course)
    assert (res.status_code, res.json()["type"]) == (200, "ASSIGNED")


def test_enroll_refused(world: World) -> None:
    closed = world.course("A", self_enroll_enabled=False)
    removed = world.course("B")
    world.enroll(removed, status="REMOVED")
    draft = world.course("C", status="DRAFT")
    for course, status, code in (
        (closed, 403, "SELF_ENROLL_NOT_ALLOWED"),
        (removed, 403, "ENROLLMENT_REMOVED"),
        (draft, 404, "NOT_FOUND"),
        (uuid.uuid4(), 404, "NOT_FOUND"),
    ):
        res = enroll(world, course)
        assert (res.status_code, res.json()["code"]) == (status, code)
    assert world.mine() == []
