"""The home page of each space: GET /me/home, /teaching/home and /admin/overview."""

from __future__ import annotations

from typing import Any

from course_world import EMAIL, World, make_admin, sign_in, with_role
from test_course_learners_api import day
from test_course_management_api import teaches
from test_exam_list_api import attempt, exam, hours

# ---------- Learning


def test_learner_home_empty(world: World) -> None:
    home = world.get("/me/home")
    assert home["resume"] is None
    assert home["todo"] == home["exams"] == home["certificates"] == home["suggestions"] == []
    assert home["overdue"] == home["dueSoon"] == home["todoCount"] == 0


def test_resume_is_what_was_studied_last(world: World) -> None:
    late, last, old = (world.course(t) for t in ("Trễ hạn", "Học gần nhất", "Học trước đó"))
    world.enroll(late, type="ASSIGNED", due_date=day(-1))
    for course, at in ((last, "2026-12-20T00:00:00Z"), (old, "2026-12-01T00:00:00Z")):
        first, second = world.lessons(course, "PUBLISHED", "PUBLISHED")
        enrollment = world.enroll(
            course, last_lesson_id=first, last_accessed_at=at, progress_pct=50
        )
        world.execute(
            "INSERT INTO learning.lesson_progress (enrollment_id, user_id, lesson_id, status) "
            "VALUES (:e, :u, :l, 'COMPLETED')",
            e=enrollment,
            u=world.learner,
            l=first,
        )
        if course == last:
            wanted = second
    home = world.get("/me/home")
    assert home["resume"]["enrollment"]["courseTitle"] == "Học gần nhất"
    assert home["resume"]["lesson"]["id"] == str(wanted)  # the one after the lesson finished
    assert [e["courseTitle"] for e in home["todo"]] == ["Trễ hạn", "Học trước đó"]
    assert (home["overdue"], home["dueSoon"], home["todoCount"]) == (1, 0, 2)


def test_nothing_opened_yet_resumes_the_most_urgent(world: World) -> None:
    for title, due in (("Không hạn", None), ("Còn 5 ngày", day(5)), ("Còn 2 ngày", day(2))):
        world.enroll(world.course(title), type="ASSIGNED", due_date=due)
    done = world.course("Xong rồi")
    world.enroll(done, status="COMPLETED", progress_pct=100)
    home = world.get("/me/home")
    assert home["resume"]["enrollment"]["courseTitle"] == "Còn 2 ngày"
    assert home["resume"]["lesson"] is None  # the course has no lesson
    assert [e["courseTitle"] for e in home["todo"]] == ["Còn 5 ngày", "Không hạn"]
    assert home["dueSoon"] == 2


def test_learner_exams_are_those_still_to_take(world: World) -> None:
    exam(world, "Sắp mở", 24, 48)
    exam(world, "Đã đóng", -48, -24)
    used = exam(world, "Hết lượt", max_attempts=1)
    attempt(world, used, 1)
    exam(world, "Đang mở", close_in=1)
    taking = exam(world, "Đang làm", close_in=5, max_attempts=1)
    world.insert(
        "exam.exam_attempts",
        exam_id=taking,
        user_id=world.learner,
        attempt_no=1,
        status="IN_PROGRESS",
        started_at=hours(-0.1),
        deadline_at=hours(0.4),
    )
    exams = world.get("/me/home")["exams"]
    assert [(e["title"], e["taking"]) for e in exams] == [
        ("Đang làm", True),
        ("Đang mở", False),
        ("Sắp mở", False),
    ]


def test_suggestions_leave_out_courses_ever_joined(world: World) -> None:
    joined, removed = world.course("Đang học"), world.course("Đã bị gỡ")
    world.enroll(joined)
    world.enroll(removed, status="REMOVED")
    world.course("Không tự đăng ký", self_enroll_enabled=False)
    world.course("Của CNTT", departments=(world.it,))
    world.course("Cũ hơn")
    world.course("Mới nhất")
    home = world.get("/me/home")
    assert [c["title"] for c in home["suggestions"]] == ["Mới nhất", "Cũ hơn"]


# ---------- Teaching


def as_instructor(world: World, role: str = "TRAINING_MANAGER") -> None:
    with_role(world, world.instructor, role)
    sign_in(world, "gv@x.internal")


def tasks(world: World) -> list[tuple[str, str]]:
    return [(t["kind"], t["title"]) for t in world.get("/teaching/home")["tasks"]]


def request(world: World, course: Any, by: Any, status: str, at: str) -> None:
    world.insert(
        "content.course_publish_requests",
        course_id=course,
        requested_by=by,
        requested_at=at,
        status=status,
        decided_by=None if status == "PENDING" else world.instructor,
        decided_at=None if status == "PENDING" else at,
        decision_note="Sửa lại" if status == "REJECTED" else None,
    )


def test_teaching_home_is_for_instructors(world: World) -> None:
    assert world.client.get("/teaching/home").status_code == 403
    assert world.client.get("/admin/overview").status_code == 403


def test_course_tasks(world: World) -> None:
    helper = world.user("phu@x.internal", "Người Phụ")
    waiting = teaches(world, world.course("Chờ duyệt", has_unpublished_changes=True))
    teaches(world, world.course("Có thay đổi", has_unpublished_changes=True))
    teaches(world, world.course("Yên ổn"))
    teaches(world, world.course("Nháp", status="DRAFT", published_at=None))
    world.course("Của người khác", has_unpublished_changes=True)
    rejected = teaches(world, world.course("Bị từ chối", has_unpublished_changes=True))
    request(world, waiting, helper, "REJECTED", "2026-12-01T00:00:00Z")
    request(world, waiting, helper, "PENDING", "2026-12-02T00:00:00Z")
    request(world, rejected, helper, "REJECTED", "2026-12-03T00:00:00Z")
    for course in (waiting, rejected):
        world.execute(
            "INSERT INTO content.course_instructors (course_id, user_id, is_owner, assigned_by) "
            "VALUES (:c, :u, false, :u)",
            c=course,
            u=helper,
        )
    as_instructor(world)
    home = world.get("/teaching/home")
    assert (home["published"], home["drafts"], home["taskCount"]) == (4, 1, 3)
    assert home["tasks"][0]["person"] == "Người Phụ"
    # Rejected by the user: to them it is a course with edits waiting, like the other.
    assert sorted(tasks(world)) == [
        ("APPROVE_COURSE", "Chờ duyệt"),
        ("PUBLISH_CHANGES", "Bị từ chối"),
        ("PUBLISH_CHANGES", "Có thay đổi"),
    ]

    with_role(world, helper, "INSTRUCTOR")
    sign_in(world, "phu@x.internal")
    [task] = world.get("/teaching/home")["tasks"]  # the one sent only waits
    assert (task["kind"], task["title"], task["person"], task["isOwner"]) == (
        "REQUEST_REJECTED",
        "Bị từ chối",
        "Trần Giảng Viên",
        False,
    )


def test_exam_tasks_and_exams_near(world: World) -> None:
    grading = exam(world, "Chờ chấm", -3, -1)
    attempt(world, grading, 1, "PENDING_GRADING")
    graded = exam(world, "Chờ công bố", -3, -1)
    attempt(world, graded, 1)
    published = exam(world, "Đã công bố", -3, -1, results_published_at=hours(-0.5))
    attempt(world, published, 1)
    exam(world, "Không ai làm", -3, -1)
    exam(world, "Sắp mở", 24, 48)
    ongoing = exam(world, "Đang mở")
    attempt(world, ongoing, 1)
    exam(world, "Bản nháp", status="DRAFT")
    as_instructor(world)
    assert tasks(world) == [("GRADE_EXAM", "Chờ chấm"), ("PUBLISH_RESULTS", "Chờ công bố")]
    exams = world.get("/teaching/home")["exams"]
    assert [(e["title"], e["state"], e["candidates"], e["submitted"]) for e in exams] == [
        ("Đang mở", "ONGOING", 1, 1),
        ("Sắp mở", "UPCOMING", 1, 0),
    ]


def test_courses_with_the_most_overdue_first(world: World) -> None:
    calm, late = teaches(world, world.course("Ổn")), teaches(world, world.course("Trễ"))
    teaches(world, world.course("Chưa có người học"))
    other = world.user("other@x.internal", "Người Khác")
    world.enroll(calm)
    world.enroll(calm, user_id=other, status="COMPLETED", progress_pct=100)
    world.enroll(late, type="ASSIGNED", due_date=day(-1))
    world.enroll(late, user_id=other, status="REMOVED")
    as_instructor(world)
    courses = world.get("/teaching/home")["courses"]
    assert [(c["title"], c["learners"]) for c in courses] == [("Trễ", 1), ("Ổn", 2)]
    assert courses[0]["states"] == {"completed": 0, "inProgress": 0, "notStarted": 0, "overdue": 1}
    assert courses[1]["states"] == {"completed": 1, "inProgress": 0, "notStarted": 1, "overdue": 0}


# ---------- Admin


def test_admin_overview(world: World) -> None:
    world.user("off@x.internal", "Đã Nghỉ", status="DISABLED")
    for _ in range(5):
        sign_in(world, EMAIL, "sai-mat-khau-roi")
    sign_in(world, "khong-co@x.internal", "sai-mat-khau-roi")
    make_admin(world)
    created = world.client.post("/departments", json={"code": "NS", "name": "Nhân sự"})
    assert created.status_code == 201, created.text

    page = world.get("/admin/overview")
    # The learner, the instructor (without the role here) and the admin.
    assert page["accounts"] == {
        "active": 3,
        "disabled": 1,
        "learnersOnly": 2,
        "instructors": 0,
        "trainingManagers": 0,
        "admins": 1,
        "noDepartment": 2,
        "neverSignedIn": 1,
    }
    assert len(page["logins"]) == 14
    assert page["logins"][-1] == {"day": day(0), "users": 2, "failed": 6}
    assert [x["fullName"] for x in page["locked"]] == ["Nguyễn Minh Anh"]
    assert page["certificateLayoutSet"] is False
    [entry] = page["activity"]
    assert (entry["action"], entry["subject"], entry["actorName"]) == (
        "department.create",
        "Nhân sự",
        "Lê Thu Hà",
    )

    # What the page links to.
    names = [u["fullName"] for u in world.get("/users", missing="LOGIN")["items"]]
    assert sorted(names) == ["Trần Giảng Viên", "Đã Nghỉ"]
    page = world.get("/users", missing="DEPARTMENT", status="ACTIVE")
    assert page["totalCount"] == 2
