"""UC-16 2d, uploading the slides of a lesson."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
from course_world import EMAIL, World
from fpdf import FPDF
from test_course_management_api import sign_in, teaches
from test_course_outline_api import ok, outline, refused, scalar
from test_course_outline_api import teach as teach
from test_course_teaching_api import rows
from test_slide_lesson_api import give_deck, slide_lesson
from test_video_upload_api import asset, start, upload, work
from test_video_upload_api import s3 as s3

from xlearn_ai.workers import slides as converter

TEACHER = "gv@x.internal"


def pdf(*texts: str) -> bytes:
    document = FPDF(orientation="L", unit="pt", format=(405, 720))
    document.set_font("Helvetica", size=30)
    for text in texts:
        document.add_page()
        document.cell(text=text)
    return bytes(document.output())


def document(world: World, status: str = "PROCESSING", **values: Any) -> uuid.UUID:
    return asset(
        world,
        status,
        **{
            "kind": "DOCUMENT",
            "storage_key": f"slides/{uuid.uuid4()}/original.pdf",
            "original_filename": "moi.pdf",
            "mime_type": "application/pdf",
            "duration_ms": None,
            **values,
        },
    )


def give(world: World, lesson: Any, media: Any) -> Any:
    return world.client.put(f"/lessons/{lesson}/slides", json={"mediaId": str(media)})


def read(world: World, lesson: Any) -> Any:
    return world.get(f"/authoring/lessons/{lesson}/slides")


def seen(world: World, lesson: Any) -> list[str]:
    """By learners."""
    sign_in(world, EMAIL)
    shown = [slide["textContent"] for slide in world.get(f"/lessons/{lesson}/slides")["slides"]]
    sign_in(world, TEACHER)
    return shown


@pytest.fixture
def lesson(teach: World) -> uuid.UUID:
    """Published, with two pages learners have."""
    course = teaches(teach, teach.course("Khóa"))
    made = slide_lesson(teach, course)
    give_deck(teach, made, 2)
    teach.enroll(course)
    return made


def course_of(world: World, lesson: uuid.UUID) -> Any:
    return scalar(world, "SELECT course_id FROM content.lessons WHERE id = :l", l=lesson)


def in_outline(world: World, lesson: uuid.UUID) -> Any:
    [module] = outline(world, course_of(world, lesson))["modules"]
    return module["lessons"][0]


def test_takes_pptx_and_pdf_only(teach: World, lesson: uuid.UUID, s3: None) -> None:
    """415 for other files, 413 over 50 MB."""
    for name in ("a.ppt", "a.odp", "a.docx", "a.key", "pdf"):
        refused(start(teach, name, 10), 415, "UNSUPPORTED_MEDIA_TYPE")
    for name in ("a.pdf", "Bài.PPTX"):
        refused(start(teach, name, 50 * 1024**2 + 1), 413, "FILE_TOO_LARGE")
        media = ok(start(teach, name, 50 * 1024**2), 201)["mediaId"]
        assert teach.get(f"/media/{media}")["kind"] == "DOCUMENT"
        refused(give(teach, lesson, media), 404, "NOT_FOUND")  # not sent yet
        assert teach.client.delete(f"/media/{media}").status_code == 204

    refused(give(teach, lesson, asset(teach)), 404, "NOT_FOUND")  # a video
    foreign = document(teach, uploaded_by=teach.user("khac@x.internal", "Người khác"))
    refused(give(teach, lesson, foreign), 404, "NOT_FOUND")
    # A document is no video either, and only slide lessons take one.
    media = document(teach)
    refused(
        teach.client.put(f"/lessons/{lesson}/video", json={"mediaId": str(media)}),
        400,
        "VALIDATION_FAILED",
    )
    [text] = teach.lessons(teaches(teach, teach.course("Khác")), "PUBLISHED")
    refused(give(teach, text, media), 400, "VALIDATION_FAILED")
    refused(teach.client.get(f"/authoring/lessons/{text}/slides"), 400, "VALIDATION_FAILED")
    # A file makes one deck.
    ok(give(teach, lesson, media))
    other = slide_lesson(teach, teaches(teach, teach.course("Ba")))
    refused(give(teach, other, media), 409, "MEDIA_IN_USE")
    sign_in(teach, EMAIL)
    refused(teach.client.get(f"/authoring/lessons/{lesson}/slides"), 403, "FORBIDDEN")


def test_a_processed_file_becomes_a_draft_deck(
    teach: World, lesson: uuid.UUID, s3: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pages in order with image, text and speaker notes for the instructor."""
    data = pdf("One", "Two", "Three")
    media = upload(teach, "Bài giảng.pptx", data)
    work()
    # Nobody has asked for it yet: a file waits until it belongs to a lesson.
    assert teach.get(f"/media/{media}")["status"] == "PROCESSING"

    given = ok(give(teach, lesson, media))
    assert (given["deck"]["status"], given["deck"]["version"]) == ("DRAFT", 2)
    assert (given["deck"]["source"]["status"], given["deck"]["slides"]) == ("PROCESSING", [])
    assert in_outline(teach, lesson)["contentState"] == "PROCESSING"

    # LibreOffice may not be here: the file is a PDF already, its notes are made up.
    monkeypatch.setattr(converter, "speaker_notes", lambda _: ["Ghi chú một", None, "Ba"])
    monkeypatch.setattr(converter, "office_to_pdf", lambda source, folder, stop: source)
    work()
    deck = read(teach, lesson)["deck"]
    assert (deck["source"]["status"], deck["source"]["processingPct"]) == ("READY", 100)
    assert deck["source"]["originalFilename"] == "Bài giảng.pptx"
    assert [(s["position"], s["textContent"], s["speakerNotes"]) for s in deck["slides"]] == [
        (1, "One", "Ghi chú một"),
        (2, "Two", None),
        (3, "Three", "Ba"),
    ]
    image = httpx.get(deck["slides"][1]["imageUrl"], timeout=60)
    assert image.headers["content-type"] == "image/webp"
    assert image.content[8:12] == b"WEBP"
    row = in_outline(teach, lesson)
    assert (row["contentState"], row["slideCount"]) == ("READY", 3)
    work()  # nothing is left to do
    assert len(read(teach, lesson)["deck"]["slides"]) == 3


def test_learners_keep_the_accepted_deck(teach: World, lesson: uuid.UUID, s3: None) -> None:
    """Until the course is published again."""
    tag = teach.client.get(f"/authoring/lessons/{lesson}").headers["ETag"]
    assert not in_outline(teach, lesson)["hasUnpublishedChanges"]
    ok(give(teach, lesson, upload(teach, "a.pdf", pdf("New"))))
    preview = teach.get(f"/authoring/lessons/{lesson}/preview")
    assert len(preview["slides"]) == 2  # still being processed
    work()
    assert seen(teach, lesson) == ["Chữ 1", "Chữ 2"]
    assert in_outline(teach, lesson)["hasUnpublishedChanges"]
    assert teach.get("/authoring/courses")["items"][0]["hasUnpublishedChanges"]
    body = read(teach, lesson)
    assert (body["published"]["version"], body["published"]["slideCount"]) == (1, 2)
    preview = teach.get(f"/authoring/lessons/{lesson}/preview")
    assert [slide["textContent"] for slide in preview["slides"]] == ["New"]
    # A form open meanwhile can still be saved.
    assert teach.client.get(f"/authoring/lessons/{lesson}").headers["ETag"] == tag


def test_replacing_the_file_makes_a_new_version(teach: World, lesson: uuid.UUID, s3: None) -> None:
    """The accepted deck is untouched."""
    first = upload(teach, "a.pdf", pdf("A"))
    ok(give(teach, lesson, first))
    work()
    second = upload(teach, "b.pdf", pdf("B", "C"))
    ok(give(teach, lesson, second))
    ok(give(teach, lesson, second))  # sent twice
    work()
    deck = read(teach, lesson)["deck"]
    assert (deck["version"], [s["textContent"] for s in deck["slides"]]) == (3, ["B", "C"])
    found = rows(
        teach,
        "SELECT version, status FROM content.slide_decks WHERE lesson_id = :l ORDER BY version",
        l=lesson,
    )
    assert [(row["version"], row["status"]) for row in found] == [
        (1, "ACCEPTED"),
        (2, "SUPERSEDED"),
        (3, "DRAFT"),
    ]
    assert seen(teach, lesson) == ["Chữ 1", "Chữ 2"]


def test_the_draft_can_be_dropped(teach: World, lesson: uuid.UUID) -> None:
    """Back to what learners have."""
    media = document(teach)
    ok(give(teach, lesson, media))
    body = ok(teach.client.delete(f"/lessons/{lesson}/slides"))
    assert (body["deck"]["version"], body["deck"]["status"]) == (1, "ACCEPTED")
    assert len(body["deck"]["slides"]) == 2
    row = in_outline(teach, lesson)
    assert (row["contentState"], row["hasUnpublishedChanges"]) == ("READY", False)
    assert not teach.get("/authoring/courses")["items"][0]["hasUnpublishedChanges"]
    work()  # the file is not wanted any more
    assert teach.get(f"/media/{media}")["status"] == "PROCESSING"
    again = ok(teach.client.delete(f"/lessons/{lesson}/slides"))  # nothing left to drop
    assert (again["deck"]["version"], again["published"]) == (1, body["published"])


def test_a_file_that_cannot_be_read_says_why(
    teach: World, lesson: uuid.UUID, s3: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FAILED with its failure_code; the lesson keeps its slides."""
    monkeypatch.setattr(converter, "has_office", lambda: False)
    deck = {}
    for name, data, code in (
        ("a.pdf", b"not a document" * 50, "UNREADABLE"),
        ("b.pptx", b"not a document" * 50, "UNREADABLE"),
        ("c.pptx", converter.OLE_MAGIC + "EncryptedPackage".encode("utf-16-le"), None),
    ):
        ok(give(teach, lesson, upload(teach, name, data)))
        work()
        deck = read(teach, lesson)["deck"]
        expected = code or "PASSWORD_PROTECTED"
        assert (deck["source"]["status"], deck["source"]["failureCode"]) == ("FAILED", expected)
        assert deck["slides"] == []
        assert in_outline(teach, lesson)["contentState"] == "FAILED"
    assert seen(teach, lesson) == ["Chữ 1", "Chữ 2"]
    assert len(teach.get(f"/authoring/lessons/{lesson}/preview")["slides"]) == 2


def test_speaker_notes_never_reach_learners(teach: World, lesson: uuid.UUID) -> None:
    """Neither in getLesson nor in getLessonSlides (Q-59)."""
    assert read(teach, lesson)["deck"]["slides"][0]["speakerNotes"] == "Ghi chú 1"
    sign_in(teach, EMAIL)
    for path in (f"/lessons/{lesson}", f"/lessons/{lesson}/slides"):
        answer = teach.client.get(path)
        assert answer.status_code == 200
        assert "Ghi chú" not in answer.text and "speakerNotes" not in answer.text


def test_duplicating_takes_the_right_slides(teach: World, lesson: uuid.UUID, s3: None) -> None:
    """What learners have; of a lesson they do not have yet, the newest file."""
    ok(give(teach, lesson, upload(teach, "a.pdf", pdf("New"))))
    work()

    def copied() -> list[str]:
        course = course_of(teach, lesson)
        body = {"title": "Bản sao", "includeQuestionBank": False}
        copy = ok(teach.client.post(f"/courses/{course}/duplicate", json=body), 201)["id"]
        [module] = outline(teach, copy)["modules"]
        deck = read(teach, module["lessons"][0]["id"])["deck"]
        return [slide["textContent"] for slide in deck["slides"]]

    assert copied() == ["Chữ 1", "Chữ 2"]
    teach.execute("UPDATE content.lessons SET status = 'DRAFT' WHERE id = :l", l=lesson)
    assert copied() == ["New"]
