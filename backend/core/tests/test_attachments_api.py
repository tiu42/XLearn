"""Attachments of courses and lessons (UC-06 2a, UC-16 step 2, Figma 318:17999 "Tài liệu")."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from course_world import EMAIL, World
from test_course_management_api import sign_in, teaches, with_role
from test_course_outline_api import ok, refused, republish, scalar
from test_course_outline_api import teach as teach

from xlearn_core.common import storage


@pytest.fixture(autouse=True)
def no_s3(monkeypatch: pytest.MonkeyPatch) -> None:
    """Uploads complete without object storage; signed links are computed locally anyway."""
    monkeypatch.setattr(storage, "start_upload", lambda key, mime: "upload-1")
    monkeypatch.setattr(storage, "finish_upload", lambda key, upload_id, size: True)


def upload(world: World, name: str = "Quy chế.pdf", size: int = 1200) -> str:
    begun = ok(
        world.client.post(
            "/media", json={"filename": name, "sizeBytes": size, "purpose": "ATTACHMENT"}
        ),
        201,
    )
    done = ok(world.client.post(f"/media/{begun['mediaId']}/complete"), 202)
    assert (done["kind"], done["status"]) == ("ATTACHMENT", "READY")
    media_id: str = begun["mediaId"]
    return media_id


def put_course(world: World, course: uuid.UUID, *items: dict[str, Any]) -> Any:
    return world.client.put(f"/courses/{course}/attachments", json={"items": list(items)})


def put_lesson(world: World, lesson: uuid.UUID, *items: dict[str, Any]) -> Any:
    return world.client.put(f"/lessons/{lesson}/attachments", json={"items": list(items)})


def test_upload_rules(teach: World) -> None:
    def start(name: str, size: int) -> Any:
        return teach.client.post(
            "/media", json={"filename": name, "sizeBytes": size, "purpose": "ATTACHMENT"}
        )

    refused(start("virus.exe", 10), 415, "UNSUPPORTED_MEDIA_TYPE")
    refused(start("lon.pdf", 100 * 1024**2 + 1), 413, "FILE_TOO_LARGE")
    for name in ("bang.xlsx", "slide.pptx", "anh.png", "ghi-chu.txt", "goi.zip", "van-ban.docx"):
        assert start(name, 10).status_code == 201, name
    # Never handed to the Content Worker.
    assert scalar(teach, "SELECT count(*) FROM content.media_assets WHERE kind = 'DOCUMENT'") == 0


def test_course_attachments(teach: World) -> None:
    course = teaches(teach, teach.course("An toàn"))
    teach.lessons(course, "PUBLISHED")
    tag = teach.client.get(f"/authoring/courses/{course}").headers["ETag"]
    first, second = upload(teach), upload(teach, "Checklist.xlsx", 340)
    saved = ok(
        put_course(
            teach, course, {"mediaId": second, "title": "  Danh mục kiểm tra "}, {"mediaId": first}
        )
    )
    listed = saved["attachments"]
    assert [(a["title"], a["fileName"], a["sizeBytes"]) for a in listed] == [
        ("Danh mục kiểm tra", "Checklist.xlsx", 340),
        ("Quy chế.pdf", "Quy chế.pdf", 1200),
    ]
    assert all(a["url"] for a in listed)
    assert "Danh%20m" in listed[0]["url"]  # downloads under its title

    # An open form can still be saved. Learners: nothing before the next publishing.
    assert teach.client.get(f"/authoring/courses/{course}").headers["ETag"] == tag
    assert saved["hasUnpublishedChanges"] is True
    assert teach.get("/course-slugs/khoa-1")["attachments"] == []
    republish(teach, course)

    # Then the list for anyone who sees the course, links only once joined.
    sign_in(teach, EMAIL)
    outsider = teach.get("/course-slugs/khoa-1")["attachments"]
    assert [a["url"] for a in outsider] == [None, None]
    teach.enroll(course)
    assert all(a["url"] for a in teach.get("/course-slugs/khoa-1")["attachments"])

    # Emptied, and refused for someone who does not teach it.
    refused(put_course(teach, course), 403, "FORBIDDEN")
    sign_in(teach, "gv@x.internal")
    assert ok(put_course(teach, course))["attachments"] == []


def test_what_can_be_attached(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    mine = upload(teach)
    refused(
        put_course(teach, course, {"mediaId": mine}, {"mediaId": mine}), 422, "DUPLICATE_ATTACHMENT"
    )
    refused(put_course(teach, course, {"mediaId": str(uuid.uuid4())}), 422, "UNKNOWN_ATTACHMENT")
    video = ok(teach.client.post("/media", json={"filename": "v.mp4", "sizeBytes": 10}), 201)
    refused(put_course(teach, course, {"mediaId": video["mediaId"]}), 422, "UNKNOWN_ATTACHMENT")
    pending = ok(
        teach.client.post(
            "/media", json={"filename": "a.pdf", "sizeBytes": 10, "purpose": "ATTACHMENT"}
        ),
        201,
    )
    refused(put_course(teach, course, {"mediaId": pending["mediaId"]}), 422, "ATTACHMENT_NOT_READY")
    # Someone else's upload only once it is used in the course.
    other = teach.user("gv2@x.internal", "Giảng viên 2")
    with_role(teach, other, "INSTRUCTOR")
    teach.execute(
        "INSERT INTO content.course_instructors (course_id, user_id, is_owner, assigned_by) "
        "VALUES (:c, :u, false, :o)",
        c=course,
        u=other,
        o=teach.instructor,
    )
    sign_in(teach, "gv2@x.internal")
    refused(put_course(teach, course, {"mediaId": mine}), 422, "UNKNOWN_ATTACHMENT")
    sign_in(teach, "gv@x.internal")
    ok(put_course(teach, course, {"mediaId": mine}))
    sign_in(teach, "gv2@x.internal")
    theirs = upload(teach, "Thêm.pdf")
    assert (
        len(ok(put_course(teach, course, {"mediaId": mine}, {"mediaId": theirs}))["attachments"])
        == 2
    )


def test_lesson_attachments(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    [lesson] = teach.lessons(course, "PUBLISHED")
    file = upload(teach, "Bài đọc thêm.pdf")
    view = ok(put_lesson(teach, lesson, {"mediaId": file}))
    assert [a["title"] for a in view["attachments"]] == ["Bài đọc thêm.pdf"]
    assert ok(teach.client.get(f"/authoring/lessons/{lesson}/preview"))["lesson"]["attachments"]

    sign_in(teach, EMAIL)
    teach.enroll(course)
    assert teach.get(f"/lessons/{lesson}")["attachments"] == []
    sign_in(teach, "gv@x.internal")
    republish(teach, course)
    sign_in(teach, EMAIL)
    got = teach.get(f"/lessons/{lesson}")["attachments"]
    assert got[0]["url"] and got[0]["title"] == "Bài đọc thêm.pdf"

    # Locked while a request to publish waits.
    sign_in(teach, "gv@x.internal")
    teach.execute(
        "INSERT INTO content.course_publish_requests (id, course_id, requested_by, status) "
        "VALUES (gen_random_uuid(), :c, :u, 'PENDING')",
        c=course,
        u=teach.instructor,
    )
    refused(put_lesson(teach, lesson), 409, "PUBLISH_REQUEST_PENDING")


def test_duplicating_keeps_the_files(teach: World) -> None:
    course = teaches(teach, teach.course("Nguồn"))
    [lesson] = teach.lessons(course, "PUBLISHED")
    ok(put_course(teach, course, {"mediaId": upload(teach)}))
    ok(put_lesson(teach, lesson, {"mediaId": upload(teach, "b.pdf")}))
    republish(teach, course)
    ok(put_course(teach, course))  # a draft is not copied
    copy = ok(
        teach.client.post(
            f"/courses/{course}/duplicate", json={"title": "Bản sao", "includeQuestionBank": False}
        ),
        201,
    )
    assert [a["title"] for a in copy["attachments"]] == ["Quy chế.pdf"]
    copied_lesson = scalar(
        teach, "SELECT id FROM content.lessons WHERE course_id = :c", c=copy["id"]
    )
    assert [
        a["title"] for a in teach.get(f"/authoring/lessons/{copied_lesson}")["attachments"]
    ] == ["b.pdf"]
