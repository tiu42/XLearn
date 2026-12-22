"""UC-16 2a: uploading a video, processing it and giving it to a lesson as a draft, against
PostgreSQL and, where files matter, the local object storage and FFmpeg."""

from __future__ import annotations

import asyncio
import os
import subprocess
import uuid
from pathlib import Path
from typing import Any

import boto3
import httpx
import pytest
from botocore.exceptions import BotoCoreError
from course_world import World
from sqlalchemy.ext.asyncio import create_async_engine
from test_course_management_api import sign_in, teaches, with_role
from test_course_outline_api import ok, outline, patch, refused, scalar
from test_video_lesson_api import give_video, video_lesson

from xlearn_ai.workers import media_pipeline, transcode
from xlearn_core.common import storage
from xlearn_core.modules.media import service

AI_URL = os.environ["XL_CORE_DB_URL"].replace("xl_core:xl_core", "xl_ai:xl_ai")
needs_ffmpeg = pytest.mark.skipif(not media_pipeline.has_ffmpeg(), reason="FFmpeg not found")


@pytest.fixture
def teach(world: World) -> World:
    with_role(world, world.instructor, "TRAINING_MANAGER")
    sign_in(world, "gv@x.internal")
    return world


@pytest.fixture
def s3() -> None:
    try:
        storage.ensure_bucket()
    except (BotoCoreError, boto3.exceptions.Boto3Error) as exc:
        pytest.skip(f"Object storage not reachable: {exc}")


def make_video(path: Path, *options: str) -> bytes:
    command = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:r=10:d=2"]
    subprocess.run([*command, *options, str(path)], check=True, timeout=60)
    return path.read_bytes()


def start(world: World, name: str, size: int) -> Any:
    return world.client.post("/media", json={"filename": name, "sizeBytes": size})


def upload(world: World, name: str, data: bytes) -> str:
    begun = ok(start(world, name, len(data)), 201)
    media, size = begun["mediaId"], begun["partSizeBytes"]
    numbers = list(range(1, begun["partCount"] + 1))
    parts = ok(world.client.post(f"/media/{media}/parts", json={"partNumbers": numbers}))["parts"]
    for part in parts:
        at = (part["partNumber"] - 1) * size
        assert httpx.put(part["url"], content=data[at : at + size], timeout=60).status_code == 200
    assert ok(world.client.post(f"/media/{media}/complete"), 202)["status"] == "PROCESSING"
    return str(media)


def work(times: int = 1) -> None:
    """The Content Worker takes up to so many videos, as the role it really has."""

    async def run() -> None:
        engine = create_async_engine(AI_URL)
        try:
            for _ in range(times):
                if job := await media_pipeline.claim(engine):
                    await media_pipeline.run_job(engine, job)
        finally:
            await engine.dispose()

    asyncio.run(run())


def asset(world: World, status: str = "READY", **values: Any) -> uuid.UUID:
    return world.insert(
        "content.media_assets",
        **{
            "kind": "VIDEO",
            "storage_key": f"videos/{uuid.uuid4()}/original.mp4",
            "original_filename": "moi.mp4",
            "mime_type": "video/mp4",
            "size_bytes": 1,
            "duration_ms": 5000 if status == "READY" else None,
            "status": status,
            "uploaded_by": world.instructor,
            **values,
        },
    )


def give(world: World, lesson: Any, media: Any) -> Any:
    return world.client.put(f"/lessons/{lesson}/video", json={"mediaId": str(media)})


# ---------- Uploading and processing


@needs_ffmpeg
def test_upload_process_and_play(teach: World, s3: None, tmp_path: Path) -> None:
    data = make_video(tmp_path / "a.webm", "-c:v", "libvpx", "-metadata", "title=Bí mật")
    course = teaches(teach, teach.course("Khóa"))
    lesson = video_lesson(teach, course, status="DRAFT")
    media = upload(teach, "Bài giảng.WEBM", data)
    given = ok(give(teach, lesson, media))
    assert (given["video"]["status"], given["video"]["url"]) == ("PROCESSING", None)
    [module] = outline(teach, course)["modules"]
    assert module["lessons"][0]["contentState"] == "PROCESSING"

    work()
    body = teach.get(f"/media/{media}")
    assert (body["status"], body["processingPct"], body["failureCode"]) == ("READY", 100, None)
    assert body["originalFilename"] == "Bài giảng.WEBM"
    assert abs(body["durationMs"] - 2000) < 200

    played = tmp_path / "out.mp4"
    played.write_bytes(httpx.get(body["url"], timeout=60).content)
    assert transcode.probe(played).copy_video  # H.264 that browsers play
    assert "Bí mật".encode() not in played.read_bytes()
    assert played.read_bytes().index(b"moov") < played.read_bytes().index(b"mdat")

    preview = teach.get(f"/authoring/lessons/{lesson}/preview")
    assert f"/{media}/play-1.mp4" in preview["lesson"]["video"]["url"]
    # Repeating the end of an upload changes nothing.
    assert ok(teach.client.post(f"/media/{media}/complete"), 202)["status"] == "READY"


@needs_ffmpeg
@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("chu.mp4", b"not a video at all" * 100),
        # A playlist would make FFmpeg open what it names.
        ("list.mp4", b"#EXTM3U\n#EXTINF:1,\nhttp://localhost:8333/\n#EXT-X-ENDLIST\n"),
    ],
)
def test_file_that_is_no_video(teach: World, s3: None, name: str, data: bytes) -> None:
    media = upload(teach, name, data)
    work()
    body = teach.get(f"/media/{media}")
    assert (body["status"], body["failureCode"], body["url"]) == ("FAILED", "UNREADABLE", None)


@needs_ffmpeg
def test_sound_only(teach: World, s3: None, tmp_path: Path) -> None:
    path = tmp_path / "s.mp4"
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=1", "-c:a", "aac", str(path)]
    subprocess.run(command, check=True, timeout=60)
    media = upload(teach, "s.mp4", path.read_bytes())
    work()
    assert teach.get(f"/media/{media}")["failureCode"] == "NO_VIDEO"


def test_upload_in_parts(teach: World, s3: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "PART_BYTES", 5 * 1024**2)  # the least S3 takes
    data = os.urandom(5 * 1024**2 + 10)
    begun = ok(start(teach, "a.mp4", len(data)), 201)
    media = begun["mediaId"]
    assert begun["partCount"] == 2
    res = teach.client.post(f"/media/{media}/parts", json={"partNumbers": [3]})
    refused(res, 400, "VALIDATION_FAILED")
    signed = teach.client.post(f"/media/{media}/parts", json={"partNumbers": [1, 2]})
    first, second = ok(signed)["parts"]
    httpx.put(first["url"], content=data[: 5 * 1024**2], timeout=60).raise_for_status()
    refused(teach.client.post(f"/media/{media}/complete"), 409, "UPLOAD_INCOMPLETE")
    httpx.put(second["url"], content=data[5 * 1024**2 :], timeout=60).raise_for_status()
    ok(teach.client.post(f"/media/{media}/complete"), 202)
    key = scalar(teach, "SELECT storage_key FROM content.media_assets WHERE id = :m", m=media)
    assert httpx.get(storage.signed_url(key), timeout=60).content == data
    res = teach.client.post(f"/media/{media}/parts", json={"partNumbers": [1]})
    refused(res, 409, "UPLOAD_CLOSED")


def test_cancel_and_abandon_an_upload(teach: World, s3: None) -> None:
    media = ok(start(teach, "a.mp4", 10), 201)["mediaId"]
    assert teach.client.delete(f"/media/{media}").status_code == 204
    assert teach.client.delete(f"/media/{media}").status_code == 204
    assert teach.get(f"/media/{media}")["failureCode"] == "UPLOAD_CANCELED"
    refused(
        teach.client.post(f"/media/{media}/parts", json={"partNumbers": [1]}), 409, "UPLOAD_CLOSED"
    )

    old, recent = (ok(start(teach, "a.mp4", 10), 201)["mediaId"] for _ in range(2))
    teach.execute(
        "UPDATE content.media_assets SET created_at = now() - interval '25 hours' WHERE id = :m",
        m=old,
    )

    async def clean() -> None:
        engine = create_async_engine(AI_URL)
        await media_pipeline.drop_old_uploads(engine)
        await engine.dispose()

    asyncio.run(clean())
    assert teach.get(f"/media/{old}")["failureCode"] == "UPLOAD_EXPIRED"
    assert teach.get(f"/media/{recent}")["status"] == "UPLOADING"


def test_what_may_be_uploaded(teach: World) -> None:
    refused(start(teach, "a.avi", 10), 415, "UNSUPPORTED_MEDIA_TYPE")
    refused(start(teach, "mp4", 10), 415, "UNSUPPORTED_MEDIA_TYPE")
    refused(start(teach, "a.mp4", 4 * 1024**3 + 1), 413, "FILE_TOO_LARGE")
    refused(start(teach, "a.mp4", 0), 400, "VALIDATION_FAILED")


def test_learners_do_not_upload(world: World) -> None:
    refused(start(world, "a.mp4", 10), 403, "FORBIDDEN")


def test_uploads_are_private(teach: World) -> None:
    other = teach.user("khac@x.internal", "Người khác")
    foreign = asset(teach, uploaded_by=other)
    refused(teach.client.get(f"/media/{foreign}"), 404, "NOT_FOUND")
    refused(teach.client.post(f"/media/{foreign}/complete"), 404, "NOT_FOUND")
    refused(teach.client.delete(f"/media/{foreign}"), 404, "NOT_FOUND")
    course = teaches(teach, teach.course("Khóa"))
    lesson = video_lesson(teach, course)
    refused(give(teach, lesson, foreign), 404, "NOT_FOUND")
    # Another instructor of the course may follow it.
    teach.execute(
        "UPDATE content.lessons SET draft_video_id = :m WHERE id = :l", m=foreign, l=lesson
    )
    assert teach.get(f"/media/{foreign}")["status"] == "READY"


# ---------- The queue of the Content Worker


def test_worker_leases(teach: World) -> None:
    media = asset(teach, "PROCESSING")

    async def run() -> None:
        engine = create_async_engine(AI_URL)
        try:
            job = await media_pipeline.claim(engine)
            assert job is not None and (job.id, job.attempt) == (media, 1)
            assert await media_pipeline.claim(engine) is None  # held by its lease

            for attempt in (2, 3):
                expire()
                later = await media_pipeline.claim(engine)
                assert later is not None and later.attempt == attempt
            # The one that lost it cannot write any more.
            assert not await media_pipeline._update(engine, job, "status = 'READY'")
            expire()
            assert await media_pipeline.claim(engine) is None  # given up
        finally:
            await engine.dispose()

    def expire() -> None:
        teach.execute(
            "UPDATE content.media_assets SET processing_lease_until = now() - '1s'::interval"
        )

    asyncio.run(run())
    body = teach.get(f"/media/{media}")
    assert (body["status"], body["failureCode"]) == ("FAILED", "PROCESSING_FAILED")


def test_worker_tries_again_after_an_outage(teach: World, monkeypatch: pytest.MonkeyPatch) -> None:
    media = asset(teach, "PROCESSING")

    def down(*_: object) -> None:
        raise OSError("storage is down")

    monkeypatch.setattr(media_pipeline.storage, "download", down)
    work()
    assert teach.get(f"/media/{media}")["status"] == "PROCESSING"


# ---------- The draft of a lesson


def test_published_lesson_keeps_its_video_until_publishing(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa"))
    lesson = video_lesson(teach, course)
    live = give_video(teach, lesson, 60_000)
    teach.enroll(course, user_id=teach.instructor)

    def learner() -> Any:
        return teach.get(f"/lessons/{lesson}")["video"]

    tag = teach.client.get(f"/authoring/lessons/{lesson}").headers["ETag"]
    new = asset(teach)
    res = give(teach, lesson, new)
    body = ok(res)
    assert (body["video"]["id"], body["publishedVideo"]["id"]) == (str(new), str(live))
    assert res.headers["ETag"] == tag  # an open form can still be saved
    assert learner()["durationMs"] == 60_000
    assert (
        teach.get(f"/authoring/lessons/{lesson}/preview")["lesson"]["video"]["durationMs"] == 5000
    )
    [item] = outline(teach, course)["modules"][0]["lessons"]
    assert (item["hasUnpublishedChanges"], item["contentState"]) == (True, "READY")
    assert teach.get(f"/authoring/courses/{course}")["hasUnpublishedChanges"] is True

    # While a newer one is processed, the preview plays the one learners have.
    ok(give(teach, lesson, asset(teach, "PROCESSING")))
    preview = teach.get(f"/authoring/lessons/{lesson}/preview")
    assert preview["lesson"]["video"]["durationMs"] == 60_000

    body = ok(teach.client.delete(f"/lessons/{lesson}/video"))
    assert body["video"]["id"] == str(live)
    assert teach.get(f"/authoring/courses/{course}")["hasUnpublishedChanges"] is False


def test_skipping_ahead_waits_for_publishing(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa"))
    lesson = video_lesson(teach, course)
    give_video(teach, lesson)
    teach.enroll(course, user_id=teach.instructor)
    assert ok(patch(teach, lesson, allowSeekForward=True))["allowSeekForward"] is True
    assert teach.get(f"/lessons/{lesson}")["video"]["allowSeekForward"] is False
    [item] = outline(teach, course)["modules"][0]["lessons"]
    assert item["hasUnpublishedChanges"] is True
    ok(patch(teach, lesson, allowSeekForward=False))
    [item] = outline(teach, course)["modules"][0]["lessons"]
    assert item["hasUnpublishedChanges"] is False


def test_only_video_lessons(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa"))
    [lesson] = teach.lessons(course, "PUBLISHED")
    refused(give(teach, lesson, asset(teach)), 400, "VALIDATION_FAILED")
    refused(patch(teach, lesson, allowSeekForward=True), 400, "VALIDATION_FAILED")
    assert teach.get(f"/authoring/lessons/{lesson}")["video"] is None


def test_unfinished_upload_is_not_given(teach: World) -> None:
    lesson = video_lesson(teach, teaches(teach, teach.course("Khóa")))
    refused(give(teach, lesson, asset(teach, "UPLOADING")), 404, "NOT_FOUND")


@pytest.mark.parametrize("status", ["PUBLISHED", "DRAFT"])
def test_duplicate_takes_what_learners_have(teach: World, status: str) -> None:
    course = teaches(teach, teach.course("Khóa"))
    lesson = video_lesson(teach, course, status=status)
    live, new = give_video(teach, lesson), asset(teach)
    ok(give(teach, lesson, new))
    ok(patch(teach, lesson, allowSeekForward=True))
    body = {"title": "Bản sao", "includeQuestionBank": False}
    copy = ok(teach.client.post(f"/courses/{course}/duplicate", json=body), 201)["id"]
    [module] = outline(teach, copy)["modules"]
    copied = teach.get(f"/authoring/lessons/{module['lessons'][0]['id']}")
    published = status == "PUBLISHED"
    assert copied["video"]["id"] == str(live if published else new)
    assert copied["allowSeekForward"] is not published
