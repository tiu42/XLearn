"""Changes to a published course wait for the next publishing (24/12/2026, UC-15 6b): the outline,
the lessons' settings, the information and the attached files."""

from __future__ import annotations

import uuid
from typing import Any

from course_world import EMAIL, World
from test_attachments_api import no_s3 as no_s3
from test_attachments_api import put_course, put_lesson, upload
from test_course_management_api import patch as edit_course
from test_course_management_api import sign_in, teaches
from test_course_outline_api import (
    add_lesson,
    add_module,
    doc,
    drop,
    ok,
    order,
    outline,
    patch,
    refused,
    republish,
    scalar,
    shape,
    study,
)
from test_course_outline_api import teach as teach
from test_exam_list_api import exam
from test_training_managers_api import INVITED, OWNER, ask, decide, invite

from xlearn_core.modules.courses.publish_changes import moved


def published(world: World, lessons: int = 3) -> tuple[uuid.UUID, str, list[str]]:
    """A course learners have, its chapter and its lessons, each with a text."""
    course = teaches(world, world.course("Khóa"))
    ids = [str(id_) for id_ in world.lessons(course, *["PUBLISHED"] * lessons)]
    republish(world, course)
    return course, outline(world, course)["modules"][0]["id"], ids


def learner_sees(world: World) -> Any:
    sign_in(world, EMAIL)
    page = world.get("/course-slugs/khoa-1")
    sign_in(world, OWNER)
    return page


def changes(world: World, course: uuid.UUID) -> list[tuple[Any, ...]]:
    """Kind and title, with whatever else is said."""
    found = world.get(f"/authoring/courses/{course}/publish-check")["changes"]
    return [
        (
            c["kind"],
            c["title"],
            *(
                v
                for k, v in c.items()
                if k not in ("kind", "title", "lessonId") and v not in (None, [])
            ),
        )
        for c in found
    ]


def pending(world: World, course: uuid.UUID) -> bool:
    flag: bool = world.get(f"/authoring/courses/{course}")["hasUnpublishedChanges"]
    return flag


def test_every_change_to_the_outline_waits(teach: World) -> None:
    course, module, [a, b, c] = published(teach)
    study(teach, uuid.UUID(b), teach.enroll(course), "IN_PROGRESS")
    before = learner_sees(teach)
    assert (pending(teach, course), changes(teach, course)) == (False, [])

    other = add_module(teach, course, "Chương mới")
    new = add_lesson(teach, other, "Bài mới")
    ok(patch(teach, new, body=doc("chữ")))
    ok(patch(teach, a, title="Đổi tên", isRequired=False, estimatedMinutes=7))
    ok(order(teach, course, (other, [c, new]), (module, [a])))
    tree = ok(drop(teach, course, "nothing"))
    assert shape(tree) == [("Chương mới", ["Bài 2", "Bài mới"]), ("M", ["Đổi tên"])]
    assert [(le["id"], le["status"]) for le in tree["archivedLessons"]] == [(b, "PUBLISHED")]
    assert pending(teach, course)
    assert learner_sees(teach) == before
    # The instructors read the draft everywhere, and a lesson that goes is gone for them.
    assert teach.get(f"/authoring/lessons/{c}")["moduleId"] == other
    preview = teach.get(f"/authoring/courses/{course}/preview")
    assert shape(preview) == shape(tree)
    assert teach.get(f"/authoring/lessons/{a}/preview")["lesson"]["title"] == "Đổi tên"
    refused(teach.client.get(f"/authoring/lessons/{b}"), 404, "NOT_FOUND")
    refused(teach.client.get(f"/authoring/lessons/{b}/preview"), 404, "NOT_FOUND")

    assert changes(teach, course) == [
        ("LESSON_MOVED", "Bài 2", "Chương mới", "M"),
        ("LESSON_ADDED", "Bài mới", "Chương mới"),
        ("LESSON_RENAMED", "Đổi tên", "Bài 0"),
        ("LESSON_SETTINGS", "Đổi tên", ["isRequired", "estimatedMinutes"]),
        ("LESSON_REMOVED", "Bài 1", 1),
    ]
    ok(teach.client.post(f"/courses/{course}/publish"))
    after = learner_sees(teach)
    assert shape(after) == shape(tree)
    assert after["modules"][1]["lessons"][0]["estimatedMinutes"] == 7
    assert scalar(teach, "SELECT status::text FROM content.lessons WHERE id = :b", b=b) == (
        "ARCHIVED"
    )
    assert (pending(teach, course), changes(teach, course)) == (False, [])
    assert scalar(teach, "SELECT draft_outline IS NULL FROM content.courses") is True


def test_putting_everything_back_leaves_nothing_to_publish(teach: World) -> None:
    course, module, [a, b, c] = published(teach)
    ok(order(teach, course, (module, [c, a, b])))
    assert changes(teach, course) == [("LESSON_MOVED", "Bài 2")]
    ok(order(teach, course, (module, [a, b, c])))
    assert not pending(teach, course)
    ok(drop(teach, course, b))
    assert pending(teach, course)
    ok(order(teach, course, (module, [a, b, c])))
    assert not pending(teach, course)
    ok(patch(teach, a, title="Khác"))
    ok(patch(teach, a, title="Bài 0"))
    assert not pending(teach, course)
    # An empty chapter is nothing learners would see.
    add_module(teach, course, "Trống")
    assert not pending(teach, course)


def test_a_draft_lesson_follows_the_draft_outline(teach: World) -> None:
    """Moved between chapters not published yet, renamed, then removed: at once."""
    course, module, [a, b, c] = published(teach)
    ok(order(teach, course, (module, [b, a, c])))
    one, two = add_module(teach, course, "Một"), add_module(teach, course, "Hai")
    new = add_lesson(teach, one, "Mới")
    ok(patch(teach, new, title="Tên khác", prerequisiteLessonId=c))
    ok(order(teach, course, (module, [b, a, c]), (one, []), (two, [new])))
    ok(drop(teach, course, one))
    assert teach.get(f"/authoring/lessons/{new}")["moduleId"] == two
    assert scalar(teach, "SELECT title FROM content.lessons WHERE id = :l", l=new) == "Tên khác"
    refused(patch(teach, a, prerequisiteLessonId=new), 400, "VALIDATION_FAILED")
    tree = ok(drop(teach, course, c))
    assert tree["modules"][1]["lessons"][0]["prerequisiteLessonId"] is None
    tree = ok(drop(teach, course, new))
    assert [le["id"] for le in tree["archivedLessons"]] == [c]


def test_the_information_waits(teach: World) -> None:
    course, _, _ = published(teach)
    final = exam(teach, "Thi cuối khóa", course_id=course)
    before = learner_sees(teach)
    file = upload(teach)
    ok(
        edit_course(
            teach,
            course,
            title="Tên mới",
            code="MOI-1",
            description="Dài",
            completionRule="PASS_EXAM",
            finalExamId=str(final),
        )
    )
    view = ok(put_course(teach, course, {"mediaId": file}))
    assert (view["title"], view["code"], view["finalExamId"]) == ("Tên mới", "MOI-1", str(final))
    assert len(view["attachments"]) == 1
    assert learner_sees(teach) == before
    preview = teach.get(f"/authoring/courses/{course}/preview")
    assert (preview["title"], len(preview["attachments"])) == ("Tên mới", 1)
    assert teach.get(f"/authoring/courses/{course}/outline")["courseTitle"] == "Tên mới"
    fields = ["title", "code", "description", "completionRule", "finalExamId", "attachments"]
    assert changes(teach, course) == [("COURSE_INFO", "Tên mới", fields)]
    # The code is kept for it.
    other = teaches(teach, teach.course("Khóa khác"))
    refused(edit_course(teach, other, code="MOI-1"), 409, "COURSE_CODE_TAKEN")

    ok(teach.client.post(f"/courses/{course}/publish"))
    after = learner_sees(teach)
    assert (after["title"], after["description"], after["completionRule"]) == (
        "Tên mới",
        "Dài",
        "PASS_EXAM",
    )
    assert len(after["attachments"]) == 1
    row = scalar(teach, "SELECT code FROM content.courses WHERE id = :c", c=course)
    assert (row, pending(teach, course)) == ("MOI-1", False)


def test_saving_the_information_as_it_was_leaves_no_draft(teach: World) -> None:
    course, _, _ = published(teach)
    ok(edit_course(teach, course, title="Tên mới"))
    assert pending(teach, course)
    ok(edit_course(teach, course, title="Khóa"))
    assert not pending(teach, course)
    file = upload(teach)
    ok(put_course(teach, course, {"mediaId": file}))
    assert pending(teach, course)
    ok(put_course(teach, course))
    assert not pending(teach, course)


def test_what_the_owner_decides_needs_no_publishing(teach: World) -> None:
    course, _, _ = published(teach)
    ok(edit_course(teach, course, issuesCertificate=True, title="Tên mới"))
    page = learner_sees(teach)
    assert (page["issuesCertificate"], page["title"]) == (True, "Khóa")


def test_a_missing_final_exam_in_the_draft_blocks(teach: World) -> None:
    course, _, _ = published(teach)
    final = exam(teach, "Thi", course_id=course)
    ok(edit_course(teach, course, completionRule="PASS_EXAM", finalExamId=str(final)))
    teach.execute("UPDATE exam.exams SET status = 'ARCHIVED' WHERE id = :e", e=final)
    found = teach.get(f"/authoring/courses/{course}/publish-check")
    assert [i["code"] for i in found["issues"]] == ["FINAL_EXAM_MISSING"]
    refused(teach.client.post(f"/courses/{course}/publish"), 422, "PUBLISH_CHECK_FAILED")
    assert pending(teach, course)


def test_the_files_of_a_lesson_wait(teach: World) -> None:
    course, _, [a, *_] = published(teach)
    file = upload(teach)
    tag = teach.client.get(f"/authoring/lessons/{a}").headers["ETag"]
    ok(put_lesson(teach, uuid.UUID(a), {"mediaId": file}))
    assert teach.client.get(f"/authoring/lessons/{a}").headers["ETag"] == tag
    assert changes(teach, course) == [("LESSON_SETTINGS", "Bài 0", ["attachments"])]
    ok(patch(teach, a, body=doc("khác")))
    assert changes(teach, course) == [
        ("LESSON_CONTENT", "Bài 0"),
        ("LESSON_SETTINGS", "Bài 0", ["attachments"]),
    ]


def test_an_invited_instructor_reaches_learners_only_through_the_owner(teach: World) -> None:
    """Removing a lesson, asked for, rejected, asked again and approved."""
    course, _, [_, b, _] = published(teach)
    invite(teach, course)
    before = learner_sees(teach)
    sign_in(teach, INVITED)
    ok(drop(teach, course, b))
    first = ok(ask(teach, course), 201)["publishRequest"]["id"]
    refused(edit_course(teach, course, title="Khác"), 409, "PUBLISH_REQUEST_PENDING")
    refused(put_course(teach, course), 409, "PUBLISH_REQUEST_PENDING")
    sign_in(teach, OWNER)
    assert changes(teach, course) == [("LESSON_REMOVED", "Bài 1", 0)]
    ok(decide(teach, first, "reject", "Giữ bài này"))
    assert learner_sees(teach) == before
    sign_in(teach, INVITED)
    assert len(outline(teach, course)["modules"][0]["lessons"]) == 2  # to go on from
    second = ok(ask(teach, course), 201)["publishRequest"]["id"]
    sign_in(teach, OWNER)
    ok(decide(teach, second, "approve"))
    assert shape(learner_sees(teach)) == [("M", ["Bài 0", "Bài 2"])]


def test_a_copy_is_made_of_what_learners_have(teach: World) -> None:
    course, _, [a, b, _] = published(teach)
    ok(drop(teach, course, b))
    ok(patch(teach, a, title="Khác"))
    ok(edit_course(teach, course, description="Khác"))
    body = {"title": "Bản sao", "includeQuestionBank": False}
    copy = ok(teach.client.post(f"/courses/{course}/duplicate", json=body), 201)
    assert (copy["description"], copy["hasUnpublishedChanges"]) != ("Khác", True)
    assert shape(outline(teach, copy["id"])) == [("M", ["Bài 0", "Bài 1", "Bài 2"])]


def test_the_fewest_moves() -> None:
    assert moved("abcd", "abcd") == set()
    assert moved("abcd", "dabc") == {"d"}
    assert moved("abcd", "bcda") == {"a"}
    assert moved("abc", "xacy") == set()
    assert len(moved("abc", "cba")) == 2
