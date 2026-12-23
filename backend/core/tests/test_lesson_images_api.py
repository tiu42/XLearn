"""Images in text lessons (UC-06 step 2, UC-16 step 2): uploading, saving a body that shows them
and the addresses each reading signs."""

from __future__ import annotations

import io
import uuid
from typing import Any

import pytest
from course_world import EMAIL, World
from PIL import Image
from test_course_management_api import sign_in, teaches, with_role
from test_course_outline_api import doc, ok, patch, refused, scalar
from test_course_outline_api import teach as teach

from xlearn_core.common import storage


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    monkeypatch.setattr(storage, "upload", lambda key, data, mime: files.__setitem__(key, data))
    return files


def picture(width: int = 800, height: int = 400, kind: str = "PNG") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), "teal").save(out, kind)
    return out.getvalue()


def send(world: World, lesson: uuid.UUID, data: bytes, mime: str = "image/png") -> Any:
    return world.client.post(
        f"/lessons/{lesson}/images", content=data, headers={"Content-Type": mime}
    )


def with_image(media_id: str, **attrs: Any) -> dict[str, Any]:
    body = doc("Trước ảnh")
    image = {"type": "image", "attrs": {"id": "img1", "mediaId": media_id, **attrs}}
    body["content"].append(image)
    return body


def test_upload(teach: World, stored: dict[str, bytes]) -> None:
    course = teaches(teach, teach.course("A"))
    text, quiz = teach.lessons(course, "PUBLISHED", "PUBLISHED")
    teach.execute("UPDATE content.lessons SET type = 'QUIZ' WHERE id = :l", l=quiz)

    image = ok(send(teach, text, picture(3200, 1000)), 201)
    assert (image["width"], image["height"]) == (1600, 500)
    assert image["url"]
    [(key, data)] = stored.items()
    assert key.startswith(f"lesson-images/{text}/") and key.endswith(".webp")
    assert Image.open(io.BytesIO(data)).format == "WEBP"
    # The same picture again is the same file.
    assert ok(send(teach, text, picture(3200, 1000)), 201)["mediaId"] == image["mediaId"]
    assert ok(send(teach, text, picture(20, 10, "JPEG"), "image/jpeg"), 201)["width"] == 20

    refused(send(teach, text, b"not an image"), 422, "IMAGE_UNREADABLE")
    refused(send(teach, text, b"x" * (10 * 1024 * 1024 + 1)), 413, "IMAGE_TOO_LARGE")
    wrong = refused(send(teach, quiz, picture()), 400, "VALIDATION_FAILED")
    assert wrong["errors"][0]["code"] == "NOT_A_TEXT_LESSON"
    sign_in(teach, EMAIL)  # a learner: not an instructor at all
    refused(send(teach, text, picture()), 403, "FORBIDDEN")
    other = teach.user("gv2@x.internal", "Giảng viên 2")
    with_role(teach, other, "INSTRUCTOR")
    sign_in(teach, "gv2@x.internal")  # an instructor who does not teach this course
    refused(send(teach, text, picture()), 404, "NOT_FOUND")


def test_body_with_images(teach: World, stored: dict[str, bytes]) -> None:
    course = teaches(teach, teach.course("A"))
    [lesson] = teach.lessons(course, "PUBLISHED")
    media = ok(send(teach, lesson, picture()), 201)["mediaId"]

    body = with_image(media, alt="  Sơ đồ quy trình ", width=800, height=400, src="https://x/y")
    saved = ok(patch(teach, lesson, body=body))
    image = saved["body"]["content"][1]
    assert image == {
        "type": "image",
        "attrs": {
            "id": "img1",
            "mediaId": media,
            "alt": "Sơ đồ quy trình",
            "width": 800,
            "height": 400,
        },
    }
    assert set(saved["imageUrls"]) == {media}
    preview = ok(teach.client.get(f"/authoring/lessons/{lesson}/preview"))["lesson"]
    assert set(preview["imageUrls"]) == {media}

    unknown = refused(
        patch(teach, lesson, body=with_image(str(uuid.uuid4()))), 400, "VALIDATION_FAILED"
    )
    assert unknown["errors"][0]["code"] == "UNKNOWN_IMAGE"
    malformed = refused(
        patch(teach, lesson, body=with_image("not-a-uuid")), 400, "VALIDATION_FAILED"
    )
    assert malformed["errors"][0]["code"] == "INVALID_BODY"

    # Learners get the published text with its images.
    teach.execute(
        "UPDATE content.lessons SET published_revision_id = draft_revision_id, "
        "draft_revision_id = NULL WHERE id = :l",
        l=lesson,
    )
    sign_in(teach, EMAIL)
    teach.enroll(course)
    seen = teach.get(f"/lessons/{lesson}")
    assert seen["body"]["content"][1]["attrs"]["mediaId"] == media
    assert set(seen["imageUrls"]) == {media}
    text = scalar(
        teach, "SELECT body_text FROM content.lesson_revisions WHERE lesson_id = :l", l=lesson
    )
    assert "Sơ đồ quy trình" in text
