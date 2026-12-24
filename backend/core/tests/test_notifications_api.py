"""Notifications (7.x ops.notifications; Figma 318:15268, 377:22173), "Gửi thông báo" and
due-date reminders (Core Worker)."""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import timedelta
from typing import Any

from course_world import EMAIL, World
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from test_course_learners_api import assign, day, rows
from test_course_learners_api import teach as teach
from test_course_management_api import sign_in, teaches, with_role

from xlearn_core.common.due import today_in_vietnam
from xlearn_core.jobs import due_reminders


def mine(world: World, **params: Any) -> Any:
    res = world.client.get("/me/notifications", params=params)
    assert res.status_code == 200, res.text
    return res.json()


def remind(today_offset: int = 0) -> int:
    async def run() -> int:
        engine = create_async_engine(os.environ["XL_CORE_DB_URL"])
        try:
            sessions = async_sessionmaker(engine, expire_on_commit=False)
            return await due_reminders.run(sessions, today_in_vietnam() + timedelta(today_offset))
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_assigning_tells_the_learner(teach: World) -> None:
    course = teaches(teach, teach.course("PCCC cơ sở"))
    assert assign(teach, course, userIds=[str(teach.learner)], dueDate=day(10)).status_code == 201
    # Assigned again: nobody new, nothing new.
    assert assign(teach, course, userIds=[str(teach.learner)]).status_code == 201

    sign_in(teach, EMAIL)
    page = mine(teach)
    assert page["unreadCount"] == 1
    [item] = page["items"]
    assert item["type"] == "COURSE_ASSIGNED"
    assert item["title"] == "Bạn được chỉ định khóa “PCCC cơ sở”"
    assert item["link"] == "/courses/khoa-1" and item["readAt"] is None
    assert "Hạn hoàn thành" in item["body"]


def test_reading(teach: World) -> None:
    learner = teach.learner
    ids = [
        teach.insert("ops.notifications", user_id=learner, type="COURSE_MESSAGE", title=f"Tin {i}")
        for i in range(3)
    ]
    other = teach.insert(
        "ops.notifications", user_id=teach.instructor, type="COURSE_MESSAGE", title="Khác"
    )
    sign_in(teach, EMAIL)
    first = mine(teach, limit=2)
    assert len(first["items"]) == 2 and first["page"]["hasMore"] is True
    rest = mine(teach, limit=2, cursor=first["page"]["nextCursor"])
    assert len(rest["items"]) == 1 and rest["page"]["hasMore"] is False
    assert {i["id"] for i in first["items"] + rest["items"]} == {str(i) for i in ids}

    assert teach.client.post(f"/me/notifications/{ids[0]}/read").status_code == 204
    assert teach.client.post(f"/me/notifications/{ids[0]}/read").status_code == 204
    assert mine(teach)["unreadCount"] == 2
    assert len(mine(teach, unread=True)["items"]) == 2
    assert teach.client.post(f"/me/notifications/{other}/read").status_code == 404
    assert teach.client.post(f"/me/notifications/{uuid.uuid4()}/read").status_code == 404
    assert teach.client.post("/me/notifications/read-all").status_code == 204
    assert mine(teach)["unreadCount"] == 0


def test_send_to_learners(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    done = teach.user("done@x.internal", "Đã xong")
    late = teach.user("late@x.internal", "Trễ hạn", department_id=teach.sales)
    gone = teach.user("gone@x.internal", "Đã gỡ")
    teach.enroll(course)
    teach.enroll(course, user_id=done, status="COMPLETED", completed_at="2026-12-01T00:00:00Z")
    teach.enroll(course, user_id=late, type="ASSIGNED", due_date=day(-1))
    teach.enroll(
        course,
        user_id=gone,
        status="REMOVED",
        removed_at="2026-12-01T00:00:00Z",
        removed_by=teach.instructor,
        removed_reason="x",
    )

    def send(**body: Any) -> Any:
        return teach.client.post(f"/courses/{course}/notifications", json={"title": "Họp", **body})

    assert send(body="Chiều nay họp", audience="ALL").json() == {"sent": 3}
    assert send(audience="NOT_COMPLETED").json() == {"sent": 2}
    assert send(audience="OVERDUE").json() == {"sent": 1}
    # The learner is in a department below: a row of the report is one department.
    assert send(audience="NOT_COMPLETED", departmentId=str(teach.sales)).json() == {"sent": 1}
    assert send(title="  ").status_code == 400
    [log] = rows(
        teach,
        "SELECT after FROM ops.audit_logs WHERE action = 'course.notify' "
        "ORDER BY created_at LIMIT 1",
    )
    assert log.after["sent"] == 3

    draft = teaches(teach, teach.course("Nháp", status="DRAFT"))
    res = teach.client.post(f"/courses/{draft}/notifications", json={"title": "x"})
    assert (res.status_code, res.json()["code"]) == (422, "COURSE_NOT_PUBLISHED")
    stranger = teach.user("gv2@x.internal", "Giảng viên 2")
    with_role(teach, stranger, "INSTRUCTOR")
    sign_in(teach, "gv2@x.internal")
    assert send().status_code == 404
    sign_in(teach, EMAIL)
    assert send().status_code == 403
    # Active, not overdue: ALL and NOT_COMPLETED reached them, OVERDUE did not.
    assert [i["title"] for i in mine(teach)["items"]] == ["Họp", "Họp"]


def test_due_reminders(teach: World) -> None:
    soon = teach.course("Sắp hạn")
    teach.enroll(soon, type="ASSIGNED", due_date=day(5))
    later = teach.course("Còn xa")
    teach.enroll(later, type="ASSIGNED", due_date=day(20))
    own = teach.course("Tự học")
    teach.enroll(own, due_date=day(2))  # SELF: no reminder
    finished = teach.course("Đã xong")
    teach.enroll(
        finished,
        type="ASSIGNED",
        due_date=day(3),
        status="COMPLETED",
        completed_at="2026-12-01T00:00:00Z",
    )

    assert remind() == 1
    assert remind() == 0  # once
    assert remind(4) == 1  # the last day
    assert remind(5) == 0
    teach.execute(
        "UPDATE learning.enrollments SET due_date = :d WHERE course_id = :c",
        d=today_in_vietnam() + timedelta(days=6),
        c=soon,
    )
    assert remind() == 1  # a new due date reminds again

    sign_in(teach, EMAIL)
    titles = [i["title"] for i in mine(teach)["items"]]
    assert "Khóa được chỉ định “Sắp hạn” còn 6 ngày đến hạn" in titles
    assert "Khóa được chỉ định “Sắp hạn” còn 1 ngày đến hạn" in titles
    assert all(i["type"] == "COURSE_DUE_SOON" for i in mine(teach)["items"])
