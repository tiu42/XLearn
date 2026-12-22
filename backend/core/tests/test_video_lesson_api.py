"""UC-05 video lessons without checkpoints: the video and the progress, against PostgreSQL."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from course_world import World
from sqlalchemy.exc import IntegrityError

from xlearn_shared.ids import uuid7

MINUTE = 60_000


def video_lesson(world: World, course: uuid.UUID, **values: Any) -> uuid.UUID:
    [lesson] = world.lessons(course, "PUBLISHED")
    world.execute("UPDATE content.lessons SET type = 'VIDEO' WHERE id = :l", l=lesson)
    for column, value in values.items():
        world.execute(f"UPDATE content.lessons SET {column} = :v WHERE id = :l", v=value, l=lesson)
    return lesson


def give_video(
    world: World, lesson: uuid.UUID, duration_ms: int | None = MINUTE, status: str = "READY"
) -> uuid.UUID:
    asset = world.insert(
        "content.media_assets",
        kind="VIDEO",
        storage_key=f"videos/{lesson}/{uuid7()}.mp4",
        mime_type="video/mp4",
        size_bytes=1,
        duration_ms=duration_ms,
        status=status,
        uploaded_by=world.instructor,
    )
    world.insert("content.resources", lesson_id=lesson, kind="MAIN_VIDEO", media_asset_id=asset)
    return asset


def watch(
    world: World, lesson: uuid.UUID, *played: tuple[int, int], at: int | None = None
) -> dict[str, Any]:
    """Sends one VIDEO_PROGRESS; returns the lesson's status and the codes it was refused with."""
    event = {
        "clientEventId": str(uuid7()),
        "lessonId": str(lesson),
        "type": "VIDEO_PROGRESS",
        "positionMs": played[-1][1] if at is None else at,
        "played": [{"fromMs": a, "toMs": b} for a, b in played],
    }
    res = world.client.post("/learning-events", json={"events": [event]})
    assert res.status_code == 200, res.text
    body = res.json()
    statuses = [lesson["status"] for lesson in body["lessons"]]
    return {
        "status": statuses[0] if statuses else None,
        "rejected": [r["code"] for r in body["rejected"]],
        "accepted": body["accepted"],
    }


def video_of(world: World, lesson: uuid.UUID) -> dict[str, Any]:
    body = world.get(f"/lessons/{lesson}")
    video: dict[str, Any] = body["video"]
    return {**video, "resume": body["resumePositionMs"], "status": body["progressStatus"]}


def test_video(world: World) -> None:
    course = world.course("A")
    lesson = video_lesson(world, course)
    give_video(world, lesson, 8 * MINUTE)
    world.enroll(course)

    body = world.get(f"/lessons/{lesson}")
    url = body["video"].pop("url")
    assert body["video"] == {
        "format": "MP4",
        "durationMs": 8 * MINUTE,
        "maxPositionMs": 0,
        "allowSeekForward": False,
        "checkpoints": [],
        "captions": [],
    }
    assert f"/videos/{lesson}/" in url and "X-Amz-Signature=" in url
    assert (body["resumePositionMs"], body["resumeBlockIndex"], body["resumeSlideNo"]) == (
        None,
        None,
        None,
    )


@pytest.mark.parametrize(("duration", "status"), [(MINUTE, "PROCESSING"), (None, "READY")])
def test_video_not_ready(world: World, duration: int | None, status: str) -> None:
    course = world.course("A")
    lesson = video_lesson(world, course)
    give_video(world, lesson, duration, status)
    world.enroll(course)
    assert world.get(f"/lessons/{lesson}")["video"] is None
    assert watch(world, lesson, (0, 1000))["rejected"] == ["NOT_FOUND"]


def test_watching_to_90_percent(world: World) -> None:
    course = world.course("A")
    lesson = video_lesson(world, course)
    give_video(world, lesson, 100_000)
    world.enroll(course)

    assert watch(world, lesson, (0, 30_000))["status"] == "IN_PROGRESS"
    # Sent again, as a queue does after a lost reply: counts once.
    assert watch(world, lesson, (0, 30_000), (20_000, 50_000))["status"] == "IN_PROGRESS"
    seen = video_of(world, lesson)
    assert (seen["maxPositionMs"], seen["resume"]) == (50_000, 50_000)

    assert watch(world, lesson, (50_000, 89_999))["status"] == "IN_PROGRESS"
    assert watch(world, lesson, (89_999, 90_000), at=90_000)["status"] == "COMPLETED"
    [mine] = world.get("/me/enrollments")["items"]
    assert (mine["status"], mine["progressPct"]) == ("COMPLETED", 100)


def test_cannot_skip_ahead(world: World) -> None:
    course = world.course("A")
    lesson = video_lesson(world, course)
    give_video(world, lesson, 100_000)
    world.enroll(course)

    watch(world, lesson, (0, 20_000))
    result = watch(world, lesson, (20_000, 25_000), (60_000, 99_000), at=99_000)
    assert result == {"status": "IN_PROGRESS", "rejected": ["SEEK_BLOCKED"], "accepted": 1}
    seen = video_of(world, lesson)
    # Resumes where the learner may be, not where they tried to go.
    assert (seen["maxPositionMs"], seen["resume"]) == (25_000, 25_000)

    # Going back is fine.
    assert watch(world, lesson, (5_000, 10_000))["rejected"] == []
    assert video_of(world, lesson)["resume"] == 10_000


def test_instructor_allows_skipping_ahead(world: World) -> None:
    course = world.course("A")
    lesson = video_lesson(world, course, allow_seek_forward=True)
    give_video(world, lesson, 100_000)
    world.enroll(course)

    assert video_of(world, lesson)["allowSeekForward"] is True
    result = watch(world, lesson, (0, 10_000), (50_000, 90_000))
    # Skipped over, so 50 % played: not finished.
    assert (result["status"], result["rejected"]) == ("IN_PROGRESS", [])
    seen = video_of(world, lesson)
    assert (seen["maxPositionMs"], seen["resume"]) == (90_000, 90_000)


def test_a_finished_video_seeks_freely(world: World) -> None:
    course = world.course("A")
    lesson = video_lesson(world, course)
    give_video(world, lesson, 100_000)
    world.enroll(course)

    assert watch(world, lesson, (0, 90_000))["status"] == "COMPLETED"
    assert watch(world, lesson, (95_000, 99_000), at=20_000)["rejected"] == []
    assert video_of(world, lesson)["resume"] == 20_000
    assert watch(world, lesson, (0, 1_000))["status"] == "COMPLETED"  # watching again


def test_body_describes_a_video(world: World) -> None:
    course = world.course("A")
    lesson = video_lesson(world, course)
    give_video(world, lesson)
    body = {"type": "doc", "content": [{"type": "paragraph", "attrs": {"id": "a"}}]}
    revision = world.insert(
        "content.lesson_revisions",
        lesson_id=lesson,
        revision_no=1,
        body=json.dumps(body),
        created_by=world.instructor,
        published_at="2026-12-01T00:00:00Z",
    )
    world.execute(
        "UPDATE content.lessons SET published_revision_id = :r WHERE id = :l", r=revision, l=lesson
    )
    world.enroll(course)
    assert world.get(f"/lessons/{lesson}")["body"] == body


def test_video_events_need_a_position(world: World) -> None:
    lesson = video_lesson(world, world.course("A"))
    base = {"clientEventId": str(uuid7()), "lessonId": str(lesson), "type": "VIDEO_PROGRESS"}
    for more in (
        {},
        {"positionMs": 1, "played": [{"fromMs": 5, "toMs": 5}]},
        {"positionMs": -1},
    ):
        res = world.client.post("/learning-events", json={"events": [{**base, **more}]})
        assert (res.status_code, res.json()["code"]) == (400, "VALIDATION_FAILED"), more


def test_video_events_only_for_video_lessons(world: World) -> None:
    course = world.course("A")
    [reading] = world.lessons(course, "PUBLISHED")
    world.enroll(course)
    assert watch(world, reading, (0, 1000))["rejected"] == ["LESSON_TYPE_MISMATCH"]


def test_one_main_video_per_lesson(world: World) -> None:
    lesson = video_lesson(world, world.course("A"))
    give_video(world, lesson)
    with pytest.raises(IntegrityError):
        give_video(world, lesson)
