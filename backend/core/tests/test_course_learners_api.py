"""UC-15 step 7: the learners of a course, against PostgreSQL."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from typing import Any

import pytest
from course_world import World
from sqlalchemy import text
from test_course_management_api import sign_in, teaches, with_role

from xlearn_core.common.due import today_in_vietnam

TODAY = today_in_vietnam()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


@pytest.fixture
def teach(world: World) -> World:
    with_role(world, world.instructor, "TRAINING_MANAGER")
    sign_in(world, "gv@x.internal")
    return world


def rows(world: World, sql: str, **params: Any) -> list[Any]:
    with world.engine.begin() as conn:
        return list(conn.execute(text(sql), params).mappings())


def assign(world: World, course: uuid.UUID, *, preview: bool = False, **body: Any) -> Any:
    path = f"/courses/{course}/assignments" + ("/preview" if preview else "")
    return world.client.post(path, json=body)


def enrollment(world: World, user: uuid.UUID) -> Any:
    return rows(world, "SELECT * FROM learning.enrollments WHERE user_id = :u", u=user)[0]


def test_who_may(teach: World) -> None:
    other = teach.course("Của người khác")
    enrolled = teach.enroll(other)
    someone = {"userIds": [str(teach.learner)]}
    calls: list[tuple[str, str, Any]] = [
        ("GET", f"/courses/{other}/learners", None),
        ("GET", f"/courses/{other}/assignable-users", None),
        ("POST", f"/courses/{other}/assignments", someone),
        ("POST", f"/courses/{other}/assignments/preview", someone),
        ("PATCH", f"/enrollments/{enrolled}", {"dueDate": None}),
        ("POST", f"/enrollments/{enrolled}/remove", {"reason": "Nghỉ việc"}),
    ]
    for method, path, body in calls:
        assert teach.client.request(method, path, json=body).status_code == 404, path
    sign_in(teach, "minh.anh@x.internal")
    for method, path, body in calls:
        assert teach.client.request(method, path, json=body).status_code == 403, path


def test_assign_each_kind_of_person(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    new = teach.user("moi@x.internal", "Người mới")
    own = teach.user("tu@x.internal", "Tự tham gia")
    already = teach.user("roi@x.internal", "Đã chỉ định")
    removed = teach.user("go@x.internal", "Đã gỡ")
    done = teach.user("xong@x.internal", "Xong rồi gỡ")
    off = teach.user("nghi@x.internal", "Đã khóa", status="DISABLED")
    teach.enroll(course, user_id=own, progress_pct=40)
    teach.enroll(course, user_id=already, type="ASSIGNED", due_date=day(3))
    gone = {
        "status": "REMOVED",
        "removed_at": "2026-12-01T00:00:00Z",
        "removed_by": teach.instructor,
        "removed_reason": "Nhầm",
    }
    teach.enroll(course, user_id=removed, progress_pct=20, **gone)
    teach.enroll(course, user_id=done, completed_at="2026-11-01T00:00:00Z", **gone)
    body = {"userIds": [str(u) for u in (new, own, already, removed, done, off)]}

    planned = assign(teach, course, preview=True, dueDate=day(10), **body)
    assert planned.status_code == 200, planned.text
    assert len(rows(teach, "SELECT id FROM learning.enrollments")) == 4  # nothing written
    assert not rows(teach, "SELECT id FROM learning.course_assignments")

    res = assign(teach, course, dueDate=day(10), **body)
    assert res.status_code == 201, res.text
    result = res.json()
    assert result == planned.json()
    assert (result["assigned"], result["created"]) == (4, 1)
    assert (result["converted"], result["restored"]) == (1, 2)
    assert {(s["email"], s["reason"]) for s in result["skipped"]} == {
        ("roi@x.internal", "ALREADY_ASSIGNED"),
        ("nghi@x.internal", "USER_DISABLED"),
    }
    for user, status, progress in (
        (new, "ACTIVE", 0),
        (own, "ACTIVE", 40),
        (removed, "ACTIVE", 20),
        (done, "COMPLETED", 0),
    ):
        row = enrollment(teach, user)
        assert (row["type"], row["status"], row["progress_pct"]) == ("ASSIGNED", status, progress)
        assert row["due_date"].isoformat() == day(10)
        assert row["assignment_id"] is not None
        assert row["removed_at"] is None and row["removed_reason"] is None
    assert enrollment(teach, already)["due_date"].isoformat() == day(3)  # 7c
    logs = rows(teach, "SELECT action, after FROM ops.audit_logs")
    assert [log["action"] for log in logs] == ["enrollment.assign"]
    assert logs[0]["after"]["created"] == [str(new)]


def test_assign_departments(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    head = teach.user("sep@x.internal", "Trưởng khối", department_id=teach.sales)
    teach.user("it@x.internal", "Người CNTT", department_id=teach.it)
    teach.user("nghi@x.internal", "Đã khóa", department_id=teach.sales, status="DISABLED")
    sales = {"departmentIds": [str(teach.sales)]}
    alone = assign(teach, course, preview=True, includeSubDepartments=False, **sales).json()
    assert (alone["created"], alone["skipped"]) == (1, [])
    # Someone also named by hand gets their own assignment.
    res = assign(teach, course, userIds=[str(head)], dueDate=day(5), **sales)
    assert res.json()["created"] == 2
    targets = {
        a["id"]: (a["target"], a["department_id"])
        for a in rows(teach, "SELECT * FROM learning.course_assignments")
    }
    assert targets[enrollment(teach, head)["assignment_id"]] == ("USER", None)
    assert targets[enrollment(teach, teach.learner)["assignment_id"]] == ("DEPARTMENT", teach.sales)

    # Again: nobody new, and the later assignment replaces the first.
    assert assign(teach, course, **sales).json()["assigned"] == 0
    active = rows(
        teach,
        "SELECT due_date FROM learning.course_assignments "
        "WHERE target = 'DEPARTMENT' AND is_active",
    )
    assert [a["due_date"] for a in active] == [None]


def test_assign_from_a_file(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    teach.user("ma@x.internal", "Có mã", employee_code="NV001")
    written = [" Minh.Anh@X.internal ", "minh.anh@x.internal", "nv001", "", "la@x.internal"]
    result = assign(teach, course, identifiers=written).json()
    assert (result["created"], result["unmatched"]) == (2, ["la@x.internal"])
    skipped = assign(teach, course, identifiers=["NV001"]).json()["skipped"]
    assert [(s["fullName"], s["identifier"]) for s in skipped] == [("Có mã", "NV001")]


def test_assign_refusals(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    someone = {"userIds": [str(teach.learner)]}

    def field(res: Any) -> tuple[str, str]:
        assert res.status_code == 400, res.text
        error = res.json()["errors"][0]
        return error["field"], error["code"]

    assert field(assign(teach, course, dueDate=day(-1), **someone)) == ("dueDate", "IN_THE_PAST")
    assert assign(teach, course, preview=True, dueDate=day(0), **someone).status_code == 200
    unknown = [str(uuid.uuid4())]
    assert field(assign(teach, course, userIds=unknown)) == ("userIds", "NOT_FOUND")
    assert field(assign(teach, course, departmentIds=unknown)) == ("departmentIds", "NOT_FOUND")
    assert assign(teach, course).status_code == 400  # nobody
    for status in ("DRAFT", "ARCHIVED"):
        closed = teaches(teach, teach.course(status, status=status))
        res = assign(teach, closed, **someone)
        assert (res.status_code, res.json()["code"]) == (422, "ASSIGN_NOT_PUBLISHED")


def test_list_and_filters(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    late = teach.user("tre@x.internal", "Quá hạn", department_id=teach.it)
    done = teach.user("xong@x.internal", "Đã xong", department_id=teach.sales)
    gone = teach.user("go@x.internal", "Đã gỡ")
    teach.enroll(course, enrolled_at="2026-12-10T00:00:00Z")
    teach.enroll(
        course, user_id=late, type="ASSIGNED", due_date=day(-2), enrolled_at="2026-12-01T00:00:00Z"
    )
    teach.enroll(
        course,
        user_id=done,
        status="COMPLETED",
        completed_at="2026-12-05T00:00:00Z",
        enrolled_at="2026-12-02T00:00:00Z",
    )
    teach.enroll(
        course,
        user_id=gone,
        status="REMOVED",
        removed_at="2026-12-05T00:00:00Z",
        removed_by=teach.instructor,
        removed_reason="Nhầm",
    )
    path = f"/courses/{course}/learners"

    def names(**params: Any) -> list[str]:
        return [i["fullName"] for i in teach.get(path, **params)["items"]]

    assert names() == ["Quá hạn", "Nguyễn Minh Anh", "Đã xong"]
    assert names(state="ACTIVE") == ["Quá hạn", "Nguyễn Minh Anh"]
    assert names(state="OVERDUE") == ["Quá hạn"]
    assert names(state="NOT_STARTED") == ["Nguyễn Minh Anh"]  # overdue comes first
    assert names(state="IN_PROGRESS") == []
    assert names(state="REMOVED") == ["Đã gỡ"]
    assert names(type="ASSIGNED") == ["Quá hạn"]
    assert names(departmentId=str(teach.sales)) == ["Nguyễn Minh Anh", "Đã xong"]
    assert names(q="qua han") == ["Quá hạn"]
    body = teach.get(path, q="qua han")
    assert body["stats"] == {
        "all": 3,
        "active": 2,
        "activeAssigned": 1,
        "notStarted": 1,
        "inProgress": 0,
        "completed": 1,
        "overdue": 1,
        "removed": 1,
    }
    assert (body["counts"]["all"], body["counts"]["removed"]) == (1, 0)
    first = teach.get(path, limit=1)
    second = teach.get(path, limit=2, cursor=first["page"]["nextCursor"])
    assert [i["fullName"] for i in second["items"]] == ["Nguyễn Minh Anh", "Đã xong"]
    assert second["page"]["hasMore"] is False


def test_assignable_users(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    teach.enroll(course)
    teach.enroll(teach.course("B"), user_id=teach.instructor)
    teach.user("nghi@x.internal", "Đã khóa", status="DISABLED")
    found = teach.get(f"/courses/{course}/assignable-users")
    assert [(u["fullName"], u["enrollmentType"]) for u in found] == [
        ("Nguyễn Minh Anh", "SELF"),
        ("Trần Giảng Viên", None),
    ]
    assert len(teach.get(f"/courses/{course}/assignable-users", q="minh")) == 1


def test_due_date_and_removal(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    own = teach.enroll(course)
    other = teach.user("b@x.internal", "Người B")
    given = teach.enroll(course, user_id=other, type="ASSIGNED", due_date=day(-3))

    def due(id_: uuid.UUID, value: str | None) -> Any:
        return teach.client.patch(f"/enrollments/{id_}", json={"dueDate": value})

    assert due(own, day(3)).json()["code"] == "DUE_DATE_NOT_ALLOWED"
    assert due(given, day(-1)).status_code == 400
    assert due(given, day(-3)).status_code == 200  # unchanged
    assert due(given, day(3)).json()["dueState"] == "DUE_SOON"
    assert due(given, None).json()["dueDate"] is None

    def remove(reason: str) -> Any:
        return teach.client.post(f"/enrollments/{given}/remove", json={"reason": reason})

    assert remove("   ").status_code == 400
    res = remove(" Chuyển bộ phận ")
    assert (res.json()["status"], res.json()["removedReason"]) == ("REMOVED", "Chuyển bộ phận")
    assert remove("Lần nữa").json()["code"] == "LEARNER_ALREADY_REMOVED"
    actions = rows(teach, "SELECT action FROM ops.audit_logs ORDER BY created_at")
    assert [a["action"] for a in actions] == [
        "enrollment.due_date",
        "enrollment.due_date",
        "enrollment.remove",
    ]


def test_assign_user_groups(teach: World) -> None:
    """UC-22: a group's members now, each assignment replacing the group's last one."""
    course = teaches(teach, teach.course("A"))
    title = teach.insert("core.job_titles", code="KT", name="Kế toán")
    teach.user("kt@x.internal", "Kế Toán", department_id=teach.it, job_title_id=title)
    team = teach.insert(
        "core.user_groups",
        name="Kế toán",
        type="DYNAMIC",
        criteria=json.dumps({"jobTitleIds": [str(title)]}),
        created_by=teach.instructor,
    )
    static = teach.insert(
        "core.user_groups", name="Tĩnh", type="STATIC", created_by=teach.instructor
    )
    teach.execute(
        "INSERT INTO core.user_group_members (group_id, user_id, added_by) VALUES (:g, :u, :a)",
        g=static,
        u=teach.learner,
        a=teach.instructor,
    )
    res = assign(teach, course, groupIds=[str(team), str(static)], dueDate=day(3))
    assert res.json()["created"] == 2, res.text
    by_target = {
        a["id"]: (a["target"], a["group_id"])
        for a in rows(teach, "SELECT * FROM learning.course_assignments")
    }
    assert by_target[enrollment(teach, teach.learner)["assignment_id"]] == ("GROUP", static)
    assert assign(teach, course, groupIds=[str(static)]).json()["assigned"] == 0
    active = rows(teach, "SELECT count(*) AS n FROM learning.course_assignments WHERE is_active")
    assert active[0]["n"] == 2
    unknown = assign(teach, course, groupIds=[str(uuid.uuid4())]).json()
    assert unknown["errors"][0]["field"] == "groupIds"
