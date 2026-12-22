"""UC-06 text lessons: reading one and recording progress, against PostgreSQL.

Slide lessons are in test_slide_lesson_api.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from course_world import World
from sqlalchemy import text

from xlearn_shared.ids import uuid7

BODY = {"type": "doc", "content": [{"type": "paragraph", "attrs": {"id": "b1"}}]}


def give_body(world: World, lesson: uuid.UUID) -> None:
    revision = world.insert(
        "content.lesson_revisions",
        lesson_id=lesson,
        revision_no=1,
        body=json.dumps(BODY),
        created_by=world.instructor,
        published_at="2026-10-05T00:00:00Z",
    )
    world.execute(
        "UPDATE content.lessons SET published_revision_id = :r WHERE id = :l", r=revision, l=lesson
    )


def event(lesson: uuid.UUID, type_: str, **more: Any) -> dict[str, Any]:
    return {"clientEventId": str(uuid7()), "lessonId": str(lesson), "type": type_, **more}


def send(world: World, *events: dict[str, Any]) -> Any:
    res = world.client.post("/learning-events", json={"events": events})
    assert res.status_code == 200, res.text
    return res.json()


def finish(world: World, lesson: uuid.UUID) -> Any:
    return send(world, event(lesson, "TEXT_SCROLL_END"))


def enrollment(world: World, course: uuid.UUID) -> Any:
    with world.engine.begin() as conn:
        return conn.execute(
            text(
                "SELECT status::text, progress_pct::float AS pct, last_lesson_id, completed_at, "
                "last_accessed_at FROM learning.enrollments WHERE course_id = :c"
            ),
            {"c": course},
        ).one()


def require(world: World, lesson: uuid.UUID, prerequisite: uuid.UUID) -> None:
    world.execute(
        "UPDATE content.lessons SET prerequisite_lesson_id = :p WHERE id = :l",
        p=prerequisite,
        l=lesson,
    )


def refused(world: World, lesson: uuid.UUID) -> tuple[int, str]:
    """How reading the lesson fails; recording progress must fail with the same code."""
    res = world.client.get(f"/lessons/{lesson}")
    result = finish(world, lesson)
    assert (result["accepted"], result["lessons"]) == (0, [])
    assert [r["code"] for r in result["rejected"]] == [res.json()["code"]]
    return res.status_code, res.json()["code"]


def test_needs_login(world: World) -> None:
    [lesson] = world.lessons(world.course("A"), "PUBLISHED")
    world.client.headers.pop("Authorization")
    assert world.client.get(f"/lessons/{lesson}").status_code == 401
    res = world.client.post("/learning-events", json={"events": [event(lesson, "LESSON_OPEN")]})
    assert res.status_code == 401


def test_read(world: World) -> None:
    course = world.course("A")
    [lesson] = world.lessons(course, "PUBLISHED")
    give_body(world, lesson)
    world.enroll(course)
    body = world.get(f"/lessons/{lesson}")
    assert body.pop("updatedAt").startswith("2026-10-05")
    assert body == {
        "id": str(lesson),
        "courseId": str(course),
        "title": "Bài 0",
        "type": "TEXT",
        "body": BODY,
        "progressStatus": "NOT_STARTED",
        "resumeBlockIndex": None,
        "resumeSlideNo": None,
        "resumePositionMs": None,
        "video": None,
        "attachments": [],
        "imageUrls": {},
    }
    assert enrollment(world, course).last_lesson_id is None  # reading changes nothing


def test_lesson_without_a_body(world: World) -> None:
    course = world.course("A")
    [lesson] = world.lessons(course, "PUBLISHED")
    world.enroll(course)
    body = world.get(f"/lessons/{lesson}")
    assert (body["body"], body["updatedAt"]) == (None, None)


def test_refused(world: World) -> None:
    assert refused(world, uuid7()) == (404, "NOT_FOUND")

    joined = world.course("Joined")
    _, draft = world.lessons(joined, "PUBLISHED", "DRAFT")
    world.enroll(joined)
    assert refused(world, draft) == (404, "NOT_FOUND")

    [lesson] = world.lessons(world.course("Open"), "PUBLISHED")
    assert refused(world, lesson) == (403, "NOT_ENROLLED")

    [lesson] = world.lessons(world.course("IT only", departments=(world.it,)), "PUBLISHED")
    assert refused(world, lesson) == (404, "NOT_FOUND")

    removed = world.course("Removed")
    [lesson] = world.lessons(removed, "PUBLISHED")
    world.enroll(removed, status="REMOVED")
    assert refused(world, lesson) == (403, "ENROLLMENT_REMOVED")
    world.execute("UPDATE content.courses SET status = 'ARCHIVED' WHERE id = :c", c=removed)
    assert refused(world, lesson) == (404, "NOT_FOUND")


def test_open_then_continue(world: World) -> None:
    course = world.course("A")
    first, second = world.lessons(course, "PUBLISHED", "PUBLISHED")
    world.enroll(course)

    result = send(world, event(second, "LESSON_OPEN"))
    assert result == {
        "accepted": 1,
        "rejected": [],
        "lessons": [{"lessonId": str(second), "status": "IN_PROGRESS"}],
    }
    row = enrollment(world, course)
    assert (row.status, row.pct, row.last_lesson_id) == ("ACTIVE", 0, second)
    assert row.last_accessed_at is not None

    send(world, event(second, "TEXT_PROGRESS", blockIndex=7))
    body = world.get(f"/lessons/{second}")
    assert (body["progressStatus"], body["resumeBlockIndex"]) == ("IN_PROGRESS", 7)
    assert world.get(f"/lessons/{first}")["progressStatus"] == "NOT_STARTED"


def test_prerequisite(world: World) -> None:
    course = world.course("A")
    first, second = world.lessons(course, "PUBLISHED", "PUBLISHED")
    require(world, second, first)
    world.enroll(course)
    assert refused(world, second) == (403, "PREREQUISITE_REQUIRED")

    # One offline batch may finish a lesson and then study the one it opens.
    result = send(world, event(first, "TEXT_SCROLL_END"), event(second, "LESSON_OPEN"))
    assert result["rejected"] == []
    assert world.get(f"/lessons/{second}")["progressStatus"] == "IN_PROGRESS"


def test_unpublished_prerequisite_does_not_block(world: World) -> None:
    course = world.course("A")
    hidden, lesson = world.lessons(course, "ARCHIVED", "PUBLISHED")
    require(world, lesson, hidden)
    world.enroll(course)
    assert world.get(f"/lessons/{lesson}")["progressStatus"] == "NOT_STARTED"


def test_finishing_every_required_lesson_completes_the_course(world: World) -> None:
    course = world.course("A")
    *required, optional, _ = world.lessons(course, *["PUBLISHED"] * 4, "DRAFT")
    world.execute("UPDATE content.lessons SET is_required = false WHERE id = :l", l=optional)
    world.enroll(course)

    finish(world, optional)
    assert enrollment(world, course).pct == 0
    finish(world, required[0])
    assert enrollment(world, course).pct == pytest.approx(33.33)
    assert enrollment(world, course).status == "ACTIVE"
    result = send(world, *(event(x, "TEXT_SCROLL_END") for x in required[1:]))
    assert [x["status"] for x in result["lessons"]] == ["COMPLETED", "COMPLETED"]
    done = enrollment(world, course)
    assert (done.status, done.pct) == ("COMPLETED", 100)

    # Sent again, or opened again: still finished, at the same time.
    finish(world, required[0])
    send(world, event(required[0], "LESSON_OPEN"))
    again = enrollment(world, course)
    assert (again.status, again.completed_at) == ("COMPLETED", done.completed_at)
    assert world.get(f"/lessons/{required[0]}")["progressStatus"] == "COMPLETED"


def test_only_optional_lessons(world: World) -> None:
    course = world.course("A")
    first, second = world.lessons(course, "PUBLISHED", "PUBLISHED")
    world.execute("UPDATE content.lessons SET is_required = false")
    world.enroll(course)
    finish(world, first)
    assert enrollment(world, course).pct == 50
    finish(world, second)
    assert enrollment(world, course).status == "COMPLETED"


def test_course_with_an_exam_stays_active(world: World) -> None:
    course = world.course("A", completion_rule="ALL_LESSONS_AND_EXAM")
    [lesson] = world.lessons(course, "PUBLISHED")
    world.enroll(course)
    finish(world, lesson)
    row = enrollment(world, course)
    assert (row.status, row.pct, row.completed_at) == ("ACTIVE", 100, None)


def test_event_of_another_lesson_type_and_the_rest_of_the_batch_is_kept(world: World) -> None:
    course = world.course("A")
    quiz, lesson = world.lessons(course, "PUBLISHED", "PUBLISHED")
    world.execute("UPDATE content.lessons SET type = 'QUIZ' WHERE id = :l", l=quiz)
    world.enroll(course)
    bad = event(quiz, "TEXT_SCROLL_END")
    result = send(world, bad, event(lesson, "TEXT_SCROLL_END"))
    assert result["accepted"] == 1
    assert result["rejected"] == [
        {"clientEventId": bad["clientEventId"], "code": "LESSON_TYPE_MISMATCH"}
    ]
    assert enrollment(world, course).pct == 50


def test_invalid_batches(world: World) -> None:
    [lesson] = world.lessons(world.course("A"), "PUBLISHED")
    for events in (
        [],
        [event(lesson, "TEXT_PROGRESS")],
        [event(lesson, "TEXT_PROGRESS", blockIndex=-1)],
        [event(lesson, "VIDEO_PLAY")],
        [event(lesson, "LESSON_OPEN")] * 101,
    ):
        res = world.client.post("/learning-events", json={"events": events})
        assert (res.status_code, res.json()["code"]) == (400, "VALIDATION_FAILED")
