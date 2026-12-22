"""Training managers and the instructors they invite (22/12/2026), against PostgreSQL.

The owner of a course (a training manager) creates, deletes, archives and publishes it, invites
its instructors and assigns its learners; an invited instructor writes its content and asks the
owner to publish it. Exams follow the same split."""

from __future__ import annotations

import uuid
from typing import Any

from course_world import World
from test_course_management_api import sign_in, teaches, with_role
from test_course_outline_api import add_lesson, add_module, doc, ok, patch, refused
from test_course_outline_api import teach as teach
from test_course_publishing_api import new_course
from test_course_teaching_api import rows
from test_exam_authoring_api import SETTINGS, Bank, act, assign, edit, set_paper, tag

OWNER = "gv@x.internal"
INVITED = "gv2@x.internal"


def invite(world: World, course: uuid.UUID) -> uuid.UUID:
    """An instructor, not a training manager, invited to the course."""
    person = world.user(INVITED, "Lê Mời")
    with_role(world, person, "INSTRUCTOR")
    world.execute(
        "INSERT INTO content.course_instructors (course_id, user_id, is_owner, assigned_by) "
        "VALUES (:c, :u, false, :o)",
        c=course,
        u=person,
        o=world.instructor,
    )
    return person


def course_tag(world: World, course: Any) -> dict[str, str]:
    return {"If-Match": world.client.get(f"/authoring/courses/{course}").headers["ETag"]}


def edit_course(world: World, course: Any, **values: Any) -> Any:
    return world.client.patch(f"/courses/{course}", json=values, headers=course_tag(world, course))


def outline_tag(world: World, course: Any) -> str:
    etag: str = world.client.get(f"/authoring/courses/{course}/outline").headers["ETag"]
    return etag


def ready_course(world: World) -> tuple[uuid.UUID, str, str]:
    """A draft that passes the publishing check: one chapter, one written lesson."""
    course, module = new_course(world)
    lesson = add_lesson(world, module, "Bài 1")
    ok(patch(world, lesson, body=doc("Nội dung")))
    return course, module, lesson


def ask(world: World, course: Any, note: str | None = None) -> Any:
    return world.client.post(f"/courses/{course}/publish-requests", json={"note": note})


def decide(world: World, request: str, action: str, note: str | None = None) -> Any:
    return world.client.post(f"/course-publish-requests/{request}/{action}", json={"note": note})


# ---------- Roles


def test_only_training_managers_create(teach: World) -> None:
    person = teach.user(INVITED, "Lê Mời")
    with_role(teach, person, "INSTRUCTOR")
    sign_in(teach, INVITED)
    body = {"title": "Khóa mới", "categoryId": str(teach.tech)}
    refused(teach.client.post("/courses", json=body), 403, "FORBIDDEN")
    refused(teach.client.post("/exams", json=SETTINGS), 403, "FORBIDDEN")
    assert teach.get("/me")["roles"] == ["LEARNER", "INSTRUCTOR"]

    sign_in(teach, OWNER)
    assert teach.get("/me")["roles"] == ["LEARNER", "TRAINING_MANAGER"]
    made = ok(teach.client.post("/courses", json=body), 201)
    assert made["myRole"] == "OWNER"
    assert made["publishRequest"] is None
    alone = ok(teach.client.post("/exams", json=SETTINGS), 201)
    assert alone["myRole"] == "OWNER"
    assert [(i["fullName"], i["isOwner"]) for i in alone["instructors"]] == [
        ("Trần Giảng Viên", True)
    ]
    assert {i["email"]: i["canOwn"] for i in teach.get("/instructors")} == {
        OWNER: True,
        INVITED: False,
    }


def test_a_training_manager_sees_every_course(teach: World) -> None:
    mine = teaches(teach, teach.course("Của tôi"))
    teach.course("Của người khác")
    titles = {
        c["title"]: c["myRole"] for c in teach.get("/authoring/courses", scope="ALL")["items"]
    }
    assert titles == {"Của tôi": "OWNER", "Của người khác": None}
    assert [c["title"] for c in teach.get("/authoring/courses")["items"]] == ["Của tôi"]

    invite(teach, mine)
    sign_in(teach, INVITED)
    seen = teach.get("/authoring/courses", scope="ALL")["items"]
    assert [(c["title"], c["myRole"]) for c in seen] == [("Của tôi", "INSTRUCTOR")]


# ---------- What an invited instructor may do


def test_an_invited_instructor_writes_but_does_not_manage(teach: World) -> None:
    course, module, _ = ready_course(teach)
    invite(teach, course)
    sign_in(teach, INVITED)
    view = teach.get(f"/authoring/courses/{course}")
    assert (view["myRole"], view["canManageInstructors"]) == ("INSTRUCTOR", False)

    # Content and the information of the course.
    add_lesson(teach, module, "Bài 2")
    ok(edit_course(teach, course, title="Tên mới", shortDescription="Ngắn"))
    # The same owner-only values sent back by a whole form are fine; changed ones are not.
    ok(edit_course(teach, course, selfEnrollEnabled=True, issuesCertificate=False))
    refused(edit_course(teach, course, selfEnrollEnabled=False), 403, "NOT_COURSE_OWNER")
    refused(edit_course(teach, course, issuesCertificate=True), 403, "NOT_COURSE_OWNER")

    # Managing the course is the owner's.
    for path in ("publish", "archive", "unarchive"):
        refused(teach.client.post(f"/courses/{course}/{path}"), 403, "NOT_COURSE_OWNER")
    refused(teach.client.delete(f"/courses/{course}"), 403, "NOT_COURSE_OWNER")
    refused(
        teach.client.post(f"/courses/{course}/duplicate", json={"title": "Sao"}), 403, "FORBIDDEN"
    )
    assert ok(teach.client.get(f"/courses/{course}/learners"))["items"] == []
    refused(
        teach.client.get(f"/courses/{course}/assignable-users", params={"q": "a"}),
        403,
        "NOT_COURSE_OWNER",
    )
    body = {"userIds": [str(teach.learner)]}
    refused(teach.client.post(f"/courses/{course}/assignments", json=body), 403, "NOT_COURSE_OWNER")


def test_the_owner_assigns_learners(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    invite(teach, course)
    enrollment = teach.enroll(course, type="ASSIGNED")
    sign_in(teach, INVITED)
    refused(
        teach.client.patch(f"/enrollments/{enrollment}", json={"dueDate": "2027-01-31"}),
        403,
        "NOT_COURSE_OWNER",
    )
    sign_in(teach, OWNER)
    ok(teach.client.patch(f"/enrollments/{enrollment}", json={"dueDate": "2027-01-31"}))


# ---------- Asking to publish


def test_publish_request_rejected_then_approved(teach: World) -> None:
    course, module, lesson = ready_course(teach)
    invite(teach, course)
    sign_in(teach, INVITED)

    sent = ok(ask(teach, course, "Xin duyệt"), 201)["publishRequest"]
    assert (sent["status"], sent["note"], sent["requestedBy"]["fullName"]) == (
        "PENDING",
        "Xin duyệt",
        "Lê Mời",
    )
    refused(ask(teach, course), 409, "PUBLISH_REQUEST_PENDING")
    # The content waits; the information and the bank do not.
    refused(patch(teach, lesson, body=doc("Sửa")), 409, "PUBLISH_REQUEST_PENDING")
    refused(
        teach.client.put(
            f"/courses/{course}/outline",
            json={"modules": []},
            headers={
                "If-Match": teach.client.get(f"/authoring/courses/{course}/outline").headers["ETag"]
            },
        ),
        409,
        "PUBLISH_REQUEST_PENDING",
    )
    ok(edit_course(teach, course, shortDescription="Vẫn sửa được"))
    refused(decide(teach, sent["id"], "approve"), 403, "NOT_COURSE_OWNER")
    refused(decide(teach, sent["id"], "reject", "Không"), 403, "NOT_COURSE_OWNER")

    sign_in(teach, OWNER)
    page = teach.get("/authoring/courses", awaitingApproval="true")
    assert [c["title"] for c in page["items"]] == ["Khóa mới"]
    assert (page["counts"]["awaitingApproval"], page["items"][0]["awaitingApproval"]) == (1, True)
    assert (
        teach.client.post(
            f"/course-publish-requests/{sent['id']}/reject", json={"note": ""}
        ).status_code
        == 400
    )  # a reason is needed
    rejected = ok(decide(teach, sent["id"], "reject", "Thiếu ví dụ"))["publishRequest"]
    assert (rejected["status"], rejected["decisionNote"]) == ("REJECTED", "Thiếu ví dụ")
    assert rejected["decidedBy"]["fullName"] == "Trần Giảng Viên"
    refused(decide(teach, sent["id"], "approve"), 409, "REQUEST_NOT_PENDING")

    sign_in(teach, INVITED)
    ok(patch(teach, lesson, body=doc("Có ví dụ")))  # open again
    again = ok(ask(teach, course), 201)["publishRequest"]
    sign_in(teach, OWNER)
    approved = ok(decide(teach, again["id"], "approve", "Tốt"))
    assert approved["status"] == "PUBLISHED"
    assert (approved["publishRequest"]["status"], approved["publishRequest"]["decisionNote"]) == (
        "APPROVED",
        "Tốt",
    )
    [log] = rows(teach, "SELECT after FROM ops.audit_logs WHERE action = 'course.publish'")
    assert log["after"]["requestId"] == again["id"]
    actions = [
        r["action"] for r in rows(teach, "SELECT action FROM ops.audit_logs ORDER BY created_at")
    ]
    assert actions == [
        "course.publish_request",
        "course.publish_request.reject",
        "course.publish_request",
        "course.publish",
    ]

    # Nothing new to publish now.
    sign_in(teach, INVITED)
    refused(ask(teach, course), 409, "NOTHING_TO_PUBLISH")
    assert add_module(teach, course, "Chương 2")


def test_withdraw_and_publish_directly(teach: World) -> None:
    course, _, lesson = ready_course(teach)
    invite(teach, course)
    sign_in(teach, INVITED)
    first = ok(ask(teach, course), 201)["publishRequest"]
    withdrawn = ok(decide(teach, first["id"], "withdraw"))["publishRequest"]
    assert withdrawn["status"] == "WITHDRAWN"
    ok(patch(teach, lesson, body=doc("Sửa thêm")))

    second = ok(ask(teach, course), 201)["publishRequest"]
    sign_in(teach, OWNER)
    # The owner publishing directly approves what waits.
    published = ok(teach.client.post(f"/courses/{course}/publish"))
    assert published["publishRequest"]["id"] == second["id"]
    assert published["publishRequest"]["status"] == "APPROVED"


def test_a_request_needs_a_passing_check(teach: World) -> None:
    course, _ = new_course(teach)  # one empty chapter
    invite(teach, course)
    sign_in(teach, INVITED)
    refused(ask(teach, course), 422, "PUBLISH_CHECK_FAILED")
    sign_in(teach, "minh.anh@x.internal")
    assert ask(teach, course).status_code == 403  # a learner


def test_handing_a_course_to_a_training_manager(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    invited = invite(teach, course)
    etag = course_tag(teach, course)["If-Match"]
    body = {"instructors": [{"userId": str(invited), "isOwner": True}]}
    refused(
        teach.client.put(f"/courses/{course}/instructors", json=body, headers={"If-Match": etag}),
        400,
        "VALIDATION_FAILED",
    )


# ---------- Exams


def test_an_invited_instructor_writes_the_paper_of_a_course_exam(teach: World) -> None:
    bank = Bank(teach)
    invite(teach, bank.course)
    question = bank.pick()
    sign_in(teach, INVITED)
    view = teach.get(f"/authoring/exams/{bank.draft}")
    assert view["myRole"] == "INSTRUCTOR"
    assert [(i["isOwner"], i["canOwn"]) for i in view["instructors"]] == [
        (True, True),
        (False, False),
    ]
    ok(set_paper(teach, bank.draft, [{"questionId": str(question), "points": 1}]))

    refused(edit(teach, bank.draft, title="Đổi"), 403, "NOT_EXAM_OWNER")
    refused(assign(teach, bank.draft, userIds=[teach.learner]), 403, "NOT_EXAM_OWNER")
    for action in ("publish", "open", "close", "archive", "results/publish"):
        refused(act(teach, bank.draft, action), 403, "NOT_EXAM_OWNER")
    refused(teach.client.delete(f"/exams/{bank.draft}"), 403, "NOT_EXAM_OWNER")
    body = {**SETTINGS, "courseId": str(bank.course)}
    refused(teach.client.post("/exams", json=body), 403, "FORBIDDEN")

    sign_in(teach, OWNER)
    ok(assign(teach, bank.draft, userIds=[teach.learner]))
    ok(act(teach, bank.draft, "publish"))


def test_instructors_of_an_exam_without_a_course(teach: World) -> None:
    alone = ok(teach.client.post("/exams", json=SETTINGS), 201)["id"]
    person = teach.user(INVITED, "Lê Mời")
    with_role(teach, person, "INSTRUCTOR")
    sign_in(teach, INVITED)
    assert teach.client.get(f"/authoring/exams/{alone}").status_code == 404

    sign_in(teach, OWNER)

    def put(*people: tuple[uuid.UUID, bool]) -> Any:
        body = {"instructors": [{"userId": str(u), "isOwner": o} for u, o in people]}
        return teach.client.put(f"/exams/{alone}/instructors", json=body, headers=tag(teach, alone))

    refused(put((person, True)), 400, "VALIDATION_FAILED")  # not a training manager
    view = ok(put((teach.instructor, True), (person, False)))
    assert [(i["fullName"], i["isOwner"]) for i in view["instructors"]] == [
        ("Trần Giảng Viên", True),
        ("Lê Mời", False),
    ]

    sign_in(teach, INVITED)
    assert teach.get(f"/authoring/exams/{alone}")["myRole"] == "INSTRUCTOR"
    ok(teach.client.post(f"/exams/{alone}/bank/topics", json={"name": "Nội quy"}), 201)
    refused(put((person, False), (teach.instructor, True)), 403, "NOT_EXAM_OWNER")

    # An exam of a course follows the course.
    sign_in(teach, OWNER)
    course = teaches(teach, teach.course("B"))
    of_course = ok(teach.client.post("/exams", json={**SETTINGS, "courseId": str(course)}), 201)
    body = {"instructors": [{"userId": str(teach.instructor), "isOwner": True}]}
    refused(
        teach.client.put(
            f"/exams/{of_course['id']}/instructors", json=body, headers=tag(teach, of_course["id"])
        ),
        409,
        "EXAM_HAS_COURSE",
    )
