"""UC-15 7a / UC-22 3b: department and group assignments reach people who join later."""

from __future__ import annotations

import json
import uuid
from typing import Any

from course_world import World
from sqlalchemy import text

PASSWORD = "Mot-mat-khau-kha-dai-2026"


def rows(world: World, sql: str, **params: Any) -> list[Any]:
    with world.engine.begin() as conn:
        return list(conn.execute(text(sql), params).mappings())


def enrollment(world: World, user: uuid.UUID, course: uuid.UUID) -> Any:
    found = rows(
        world,
        "SELECT * FROM learning.enrollments WHERE user_id = :u AND course_id = :c",
        u=user,
        c=course,
    )
    return found[0] if found else None


def by_department(
    world: World, course: uuid.UUID, department: uuid.UUID, *, sub: bool = True, **values: Any
) -> uuid.UUID:
    return world.insert(
        "learning.course_assignments",
        course_id=course,
        target="DEPARTMENT",
        department_id=department,
        include_sub_departments=sub,
        assigned_by=world.instructor,
        **values,
    )


def move(world: World, user: uuid.UUID, department: uuid.UUID) -> None:
    res = world.client.patch(f"/users/{user}", json={"departmentId": str(department)})
    assert res.status_code == 200, res.text


def test_moving_into_a_department(world: World, admin: uuid.UUID) -> None:
    hanoi = world.insert("core.departments", code="HN2", name="Chi nhánh 2", parent_id=world.sales)
    course = world.course("An toàn")
    assignment = by_department(world, course, world.sales, due_date="2027-01-31")
    only_sales = world.course("Chỉ khối")
    by_department(world, only_sales, world.sales, sub=False)
    closed = world.course("Đã gỡ")
    by_department(
        world, closed, world.sales, is_active=False, deactivated_at="2026-12-01T00:00:00Z"
    )
    draft = world.course("Nháp", status="DRAFT")
    by_department(world, draft, world.sales)

    person = world.user("moi@x.internal", "Người Mới", department_id=world.it)
    move(world, person, hanoi)
    got = enrollment(world, person, course)
    assert (got["type"], got["assignment_id"], str(got["due_date"])) == (
        "ASSIGNED",
        assignment,
        "2027-01-31",
    )
    assert got["enrolled_by"] == world.instructor
    for course_id in (only_sales, closed, draft):
        assert enrollment(world, person, course_id) is None
    logs = rows(world, "SELECT after FROM ops.audit_logs WHERE action = 'enrollment.auto_assign'")
    assert logs[0]["after"] == {"created": [str(person)], "converted": []}


def test_self_enrolled_converted_removed_left_alone(world: World, admin: uuid.UUID) -> None:
    course = world.course("A")
    other = world.course("B")
    by_department(world, course, world.sales)
    by_department(world, other, world.sales)
    person = world.user("moi@x.internal", "Người Mới", department_id=world.it)
    world.enroll(course, user_id=person, progress_pct=40)
    world.enroll(other, user_id=person, status="REMOVED", removed_at="2026-12-01T00:00:00Z")
    move(world, person, world.sales)
    converted = enrollment(world, person, course)
    assert (converted["type"], float(converted["progress_pct"])) == ("ASSIGNED", 40.0)
    assert enrollment(world, person, other)["status"] == "REMOVED"


def test_new_and_enabled_accounts(world: World, admin: uuid.UUID) -> None:
    course = world.course("A")
    by_department(world, course, world.sales)
    created = world.client.post(
        "/users",
        json={
            "fullName": "Người Tạo",
            "email": "tao@x.internal",
            "departmentId": str(world.sales),
            "password": PASSWORD,
        },
    )
    assert created.status_code == 201, created.text
    assert enrollment(world, uuid.UUID(created.json()["id"]), course)["type"] == "ASSIGNED"

    off = world.user("nghi@x.internal", "Đã Nghỉ", department_id=world.sales, status="DISABLED")
    assert enrollment(world, off, course) is None
    assert world.client.post(f"/users/{off}/enable").status_code in (200, 204)
    assert enrollment(world, off, course)["type"] == "ASSIGNED"


def test_import(world: World, admin: uuid.UUID) -> None:
    course = world.course("A")
    by_department(world, course, world.sales)
    code = rows(world, "SELECT code FROM core.departments WHERE id = :d", d=world.sales)[0]["code"]
    body = {
        "fileName": "nv.xlsx",
        "rows": [
            {
                "rowNo": 2,
                "fullName": "Người Nhập",
                "email": "nhap@x.internal",
                "departmentCode": code,
                "password": PASSWORD,
            }
        ],
    }
    res = world.client.post("/user-imports", json=body)
    assert res.status_code == 200, res.text
    user = rows(world, "SELECT id FROM core.users WHERE email = 'nhap@x.internal'")[0]["id"]
    assert enrollment(world, user, course)["type"] == "ASSIGNED"


def test_groups(world: World, admin: uuid.UUID) -> None:
    course = world.course("A")
    team = world.insert("core.user_groups", name="Đội", type="STATIC", created_by=admin)
    world.insert(
        "learning.course_assignments",
        course_id=course,
        target="GROUP",
        group_id=team,
        assigned_by=world.instructor,
    )
    person = world.user("moi@x.internal", "Người Mới", department_id=world.it)
    res = world.client.post(f"/user-groups/{team}/members", json={"add": ["moi@x.internal"]})
    assert res.json()["added"] == 1
    assert enrollment(world, person, course)["type"] == "ASSIGNED"

    title = world.insert("core.job_titles", code="KT", name="Kế toán")
    accountant = world.user("kt@x.internal", "Kế Toán", department_id=world.it, job_title_id=title)
    dynamic = world.insert(
        "core.user_groups",
        name="Động",
        type="DYNAMIC",
        criteria=json.dumps({"departmentIds": [str(world.sales)]}),
        created_by=admin,
    )
    world.insert(
        "learning.course_assignments",
        course_id=course,
        target="GROUP",
        group_id=dynamic,
        assigned_by=world.instructor,
    )
    assert enrollment(world, accountant, course) is None
    changed = world.client.patch(
        f"/user-groups/{dynamic}", json={"criteria": {"jobTitleIds": [str(title)]}}
    )
    assert changed.status_code == 200, changed.text
    assert enrollment(world, accountant, course)["type"] == "ASSIGNED"


def test_department_moved_under_another(world: World, admin: uuid.UUID) -> None:
    course = world.course("A")
    by_department(world, course, world.sales)
    branch = world.insert("core.departments", code="CN", name="Chi nhánh")
    person = world.user("moi@x.internal", "Người Mới", department_id=branch)
    res = world.client.patch(f"/departments/{branch}", json={"parentId": str(world.sales)})
    assert res.status_code == 200, res.text
    assert enrollment(world, person, course)["type"] == "ASSIGNED"
