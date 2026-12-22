"""Captions of uploaded videos (UC-05, UC-16 2a): reading WebVTT/SRT, attaching them to the
video the editor shows and giving them to learners."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from course_world import EMAIL, World
from test_course_management_api import sign_in, teaches, with_role
from test_course_outline_api import ok, refused, scalar
from test_course_outline_api import teach as teach
from test_video_lesson_api import give_video, video_lesson

from xlearn_core.common.captions import CaptionsError, Cue, parse

VTT = """WEBVTT

NOTE a comment
that goes on

1
00:00:01.000 --> 00:00:03.500 align:start
Xin chào <b>các bạn</b>

00:04.000 --> 00:06.000
<v Giảng viên>Hôm nay ta học
về an toàn

00:00:07.000 --> 00:00:07.000
empty span is dropped
"""

SRT = """1
00:00:05,000 --> 00:00:06,000
{\\an8}Dòng thứ hai

2
00:00:01,250 --> 00:00:02,000
Dòng đầu
"""


def test_parse() -> None:
    assert parse(("\ufeff" + VTT).encode()) == [
        Cue(1000, 3500, "Xin chào các bạn"),
        Cue(4000, 6000, "Hôm nay ta học\nvề an toàn"),
    ]
    # In time order, whatever the file's order; Windows line ends.
    assert parse(SRT.replace("\n", "\r\n").encode()) == [
        Cue(1250, 2000, "Dòng đầu"),
        Cue(5000, 6000, "Dòng thứ hai"),
    ]
    for bad in (b"", b"WEBVTT\n\nno cues here\n", "Xin chào".encode("utf-16")):
        with pytest.raises(CaptionsError):
            parse(bad)


def put(world: World, lesson: uuid.UUID, text: str, name: str = "phu-de.vtt") -> Any:
    return world.client.put(
        f"/lessons/{lesson}/captions",
        params={"fileName": name},
        content=text.encode(),
        headers={"Content-Type": "text/vtt"},
    )


def test_captions(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    lesson = video_lesson(teach, course)
    refused(put(teach, lesson, VTT), 409, "NO_VIDEO")
    live = give_video(teach, lesson)

    saved = ok(put(teach, lesson, VTT))
    assert saved["video"]["captions"]["cueCount"] == 2
    assert saved["video"]["captions"]["fileName"] == "phu-de.vtt"
    assert saved["publishedVideo"]["captions"]["cueCount"] == 2
    refused(put(teach, lesson, "WEBVTT\n"), 422, "CAPTIONS_UNREADABLE")
    refused(put(teach, lesson, "x" * (2 * 1024 * 1024 + 1)), 413, "CAPTIONS_TOO_LARGE")

    # Learners and the preview get the lines of the published video at once.
    preview = ok(teach.client.get(f"/authoring/lessons/{lesson}/preview"))
    assert [c["text"] for c in preview["lesson"]["video"]["captions"]][0] == "Xin chào các bạn"
    sign_in(teach, EMAIL)
    teach.enroll(course)
    cues = teach.get(f"/lessons/{lesson}")["video"]["captions"]
    assert cues[1] == {"startMs": 4000, "endMs": 6000, "text": "Hôm nay ta học\nvề an toàn"}
    refused(put(teach, lesson, VTT), 403, "FORBIDDEN")

    # A new video waiting for publishing gets its own; the published one keeps its.
    sign_in(teach, "gv@x.internal")
    draft = teach.insert(
        "content.media_assets",
        kind="VIDEO",
        storage_key=f"videos/{lesson}/new.mp4",
        mime_type="video/mp4",
        size_bytes=1,
        duration_ms=60_000,
        status="READY",
        uploaded_by=teach.instructor,
    )
    teach.execute("UPDATE content.lessons SET draft_video_id = :d WHERE id = :l", d=draft, l=lesson)
    view = ok(teach.client.get(f"/authoring/lessons/{lesson}"))
    assert view["video"]["captions"] is None
    view = ok(put(teach, lesson, SRT, "en.srt"))
    assert view["video"]["captions"]["cueCount"] == 2
    assert view["publishedVideo"]["captions"]["fileName"] == "phu-de.vtt"
    count = "SELECT count(*) FROM content.transcripts WHERE media_asset_id = :m"
    assert scalar(teach, count, m=live) == 1

    # Removing takes the draft video's captions only.
    view = ok(teach.client.delete(f"/lessons/{lesson}/captions"))
    assert view["video"]["captions"] is None
    assert view["publishedVideo"]["captions"]["cueCount"] == 2
    assert teach.client.delete(f"/lessons/{lesson}/captions").status_code == 200

    # Someone who does not teach the course; and a request to publish locks it.
    other = teach.user("gv2@x.internal", "Giảng viên 2")
    with_role(teach, other, "INSTRUCTOR")
    sign_in(teach, "gv2@x.internal")
    refused(put(teach, lesson, VTT), 404, "NOT_FOUND")
    sign_in(teach, "gv@x.internal")
    teach.execute(
        "INSERT INTO content.course_publish_requests (id, course_id, requested_by, status) "
        "VALUES (gen_random_uuid(), :c, :u, 'PENDING')",
        c=course,
        u=teach.instructor,
    )
    refused(put(teach, lesson, VTT), 409, "PUBLISH_REQUEST_PENDING")
