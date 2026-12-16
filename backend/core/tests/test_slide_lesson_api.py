"""UC-06 slide lessons: reading the slides and recording progress, against PostgreSQL."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from course_world import World
from sqlalchemy.exc import IntegrityError

from xlearn_shared.ids import uuid7


def slide_lesson(world: World, course: uuid.UUID) -> uuid.UUID:
    [lesson] = world.lessons(course, "PUBLISHED")
    world.execute("UPDATE content.lessons SET type = 'SLIDES' WHERE id = :l", l=lesson)
    return lesson


def give_deck(
    world: World, lesson: uuid.UUID, pages: int, *, version: int = 1, **values: Any
) -> uuid.UUID:
    deck = world.insert(
        "content.slide_decks",
        lesson_id=lesson,
        version=version,
        created_by=world.instructor,
        **{"status": "ACCEPTED", **values},
    )
    for n in range(pages, 0, -1):  # stored out of order
        image = world.insert(
            "content.media_assets",
            kind="IMAGE",
            storage_key=f"slides/{deck}/{n}.webp",
            mime_type="image/webp",
            size_bytes=1,
            status="READY",
            uploaded_by=world.instructor,
        )
        world.insert(
            "content.slides",
            deck_id=deck,
            position=n,
            title=f"Trang {n}" if n > 1 else None,
            text_content=f"Chữ {n}",
            speaker_notes=f"Ghi chú {n}",
            source_refs="[]",
            image_media_asset_id=image,
        )
    return deck


def send(world: World, lesson: uuid.UUID, type_: str, **more: Any) -> Any:
    event = {"clientEventId": str(uuid7()), "lessonId": str(lesson), "type": type_, **more}
    res = world.client.post("/learning-events", json={"events": [event]})
    assert res.status_code == 200, res.text
    return res.json()


def view(world: World, lesson: uuid.UUID, slide_no: int) -> str:
    [result] = send(world, lesson, "SLIDE_VIEW", slideNo=slide_no)["lessons"]
    return str(result["status"])


def test_slides(world: World) -> None:
    course = world.course("A")
    lesson = slide_lesson(world, course)
    give_deck(world, lesson, 5, status="SUPERSEDED")
    deck = give_deck(world, lesson, 2, version=2)
    give_deck(world, lesson, 4, version=3, status="DRAFT")
    world.enroll(course)

    body = world.get(f"/lessons/{lesson}/slides")
    assert body["lessonId"] == str(lesson)
    urls = [slide.pop("imageUrl") for slide in body["slides"]]
    # Notes are hidden unless the instructor shows them; nothing else leaks.
    assert body["slides"] == [
        {"position": 1, "title": None, "textContent": "Chữ 1", "speakerNotes": None},
        {"position": 2, "title": "Trang 2", "textContent": "Chữ 2", "speakerNotes": None},
    ]
    assert f"/slides/{deck}/1.webp?" in urls[0]
    assert "X-Amz-Signature=" in urls[0] and "X-Amz-Expires=21600" in urls[0]


def test_notes_the_instructor_shows(world: World) -> None:
    course = world.course("A")
    lesson = slide_lesson(world, course)
    give_deck(world, lesson, 1, speaker_notes_visible=True)
    world.enroll(course)
    [slide] = world.get(f"/lessons/{lesson}/slides")["slides"]
    assert slide["speakerNotes"] == "Ghi chú 1"


def test_lesson_without_an_accepted_deck(world: World) -> None:
    course = world.course("A")
    lesson = slide_lesson(world, course)
    give_deck(world, lesson, 2, status="DRAFT")
    world.enroll(course)
    assert world.get(f"/lessons/{lesson}/slides")["slides"] == []
    # Nothing to see yet, so nothing can be finished.
    assert send(world, lesson, "SLIDE_VIEW", slideNo=2)["rejected"][0]["code"] == "NOT_FOUND"
    assert world.get(f"/lessons/{lesson}")["progressStatus"] == "NOT_STARTED"


def test_who_may_not_see_slides(world: World) -> None:
    def refused(lesson: uuid.UUID) -> tuple[int, str]:
        res = world.client.get(f"/lessons/{lesson}/slides")
        return res.status_code, res.json()["code"]

    lesson = slide_lesson(world, world.course("Not joined"))
    give_deck(world, lesson, 1)
    assert refused(lesson) == (403, "NOT_ENROLLED")

    # The deck an AI video was made from is not for learners.
    course = world.course("A")
    [video] = world.lessons(course, "PUBLISHED")
    world.execute("UPDATE content.lessons SET type = 'VIDEO' WHERE id = :l", l=video)
    give_deck(world, video, 1)
    world.enroll(course)
    assert refused(video) == (404, "NOT_FOUND")

    world.client.headers.pop("Authorization")
    assert world.client.get(f"/lessons/{lesson}/slides").status_code == 401


def test_progress(world: World) -> None:
    course = world.course("A")
    lesson = slide_lesson(world, course)
    give_deck(world, lesson, 3)
    world.enroll(course)

    [opened] = send(world, lesson, "LESSON_OPEN")["lessons"]
    assert opened["status"] == "IN_PROGRESS"
    assert world.get(f"/lessons/{lesson}")["resumeSlideNo"] is None
    assert view(world, lesson, 2) == "IN_PROGRESS"
    body = world.get(f"/lessons/{lesson}")
    assert (body["resumeSlideNo"], body["resumeBlockIndex"]) == (2, None)

    assert view(world, lesson, 3) == "COMPLETED"
    assert view(world, lesson, 1) == "COMPLETED"  # going back does not undo it
    [mine] = world.get("/me/enrollments")["items"]
    assert (mine["status"], mine["progressPct"]) == ("COMPLETED", 100)


def test_a_deck_that_got_shorter(world: World) -> None:
    """Seen offline before the instructor replaced the deck."""
    course = world.course("A")
    lesson = slide_lesson(world, course)
    give_deck(world, lesson, 2)
    world.enroll(course)
    assert view(world, lesson, 9) == "COMPLETED"
    assert world.get(f"/lessons/{lesson}")["resumeSlideNo"] == 2


def test_events_of_the_other_type(world: World) -> None:
    course = world.course("A")
    slides = slide_lesson(world, course)
    give_deck(world, slides, 1)
    world.execute("UPDATE content.modules SET position = 2")
    [reading] = world.lessons(course, "PUBLISHED")
    world.enroll(course)
    for result in (
        send(world, slides, "TEXT_SCROLL_END"),
        send(world, reading, "SLIDE_VIEW", slideNo=1),
    ):
        assert result["rejected"][0]["code"] == "LESSON_TYPE_MISMATCH"


def test_slide_view_needs_a_number(world: World) -> None:
    lesson = slide_lesson(world, world.course("A"))
    for more in ({}, {"slideNo": 0}):
        event = {"clientEventId": str(uuid7()), "lessonId": str(lesson), "type": "SLIDE_VIEW"}
        res = world.client.post("/learning-events", json={"events": [{**event, **more}]})
        assert (res.status_code, res.json()["code"]) == (400, "VALIDATION_FAILED")


def test_one_accepted_deck_per_lesson(world: World) -> None:
    lesson = slide_lesson(world, world.course("A"))
    give_deck(world, lesson, 1)
    with pytest.raises(IntegrityError):
        give_deck(world, lesson, 1, version=2)
