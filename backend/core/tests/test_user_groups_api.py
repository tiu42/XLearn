"""UC-22 step 5: static and dynamic user groups."""

from __future__ import annotations

import uuid

from course_world import EMAIL, World, sign_in, with_role


def emails(world: World, group_id: str) -> set[str]:
    return {m["email"] for m in world.get(f"/user-groups/{group_id}/members")["items"]}


def test_static_group(world: World, admin: uuid.UUID) -> None:
    world.execute("UPDATE core.users SET employee_code = 'NV1' WHERE id = :u", u=world.instructor)
    res = world.client.post("/user-groups", json={"name": "Nhân viên mới T12", "type": "STATIC"})
    assert res.status_code == 201, res.text
    group = res.json()
    assert group["memberCount"] == 0
    assert group["criteria"] is None
    taken = world.client.post("/user-groups", json={"name": "nhân viên mới t12", "type": "STATIC"})
    assert taken.status_code == 409
    assert taken.json()["code"] == "GROUP_NAME_TAKEN"

    change = world.client.post(
        f"/user-groups/{group['id']}/members",
        json={"add": [EMAIL.upper(), "nv1", "ai@x.internal", "NV999"]},
    )
    assert change.status_code == 200, change.text
    assert change.json() == {
        "added": 2,
        "alreadyIn": 0,
        "removed": 0,
        "notFound": ["ai@x.internal", "NV999"],
    }
    again = world.client.post(f"/user-groups/{group['id']}/members", json={"add": [EMAIL]})
    assert again.json()["alreadyIn"] == 1
    assert emails(world, group["id"]) == {EMAIL, "gv@x.internal"}
    # A disabled account is not a member any more.
    world.execute("UPDATE core.users SET status = 'DISABLED' WHERE id = :u", u=world.instructor)
    assert world.get(f"/user-groups/{group['id']}")["memberCount"] == 1
    removed = world.client.post(
        f"/user-groups/{group['id']}/members", json={"remove": [str(world.learner)]}
    )
    assert removed.json()["removed"] == 1
    assert (
        world.client.patch(
            f"/user-groups/{group['id']}", json={"criteria": {"jobTitleIds": []}}
        ).json()["code"]
        == "GROUP_NOT_DYNAMIC"
    )


def test_dynamic_group(world: World, admin: uuid.UUID) -> None:
    title = world.insert("core.job_titles", code="CVKD", name="Chuyên viên kinh doanh")
    other = world.user("b@x.internal", "Người B", department_id=world.sales, job_title_id=title)
    world.execute("UPDATE core.users SET job_title_id = :t WHERE id = :u", t=title, u=world.learner)
    world.user("c@x.internal", "Người C", department_id=world.it, job_title_id=title)

    empty = world.client.post(
        "/user-groups", json={"name": "Rỗng", "type": "DYNAMIC", "criteria": {}}
    )
    assert empty.status_code == 422
    assert empty.json()["code"] == "GROUP_CRITERIA_EMPTY"

    res = world.client.post(
        "/user-groups",
        json={
            "name": "Kinh doanh",
            "type": "DYNAMIC",
            "criteria": {"departmentIds": [str(world.sales)], "jobTitleIds": [str(title)]},
        },
    )
    assert res.status_code == 201, res.text
    group = res.json()
    # The department and the ones below it, AND the job title.
    assert emails(world, group["id"]) == {EMAIL, "b@x.internal"}
    assert group["memberCount"] == 2
    narrow = world.client.patch(
        f"/user-groups/{group['id']}",
        json={
            "criteria": {
                "departmentIds": [str(world.sales)],
                "includeSubDepartments": False,
                "jobTitleIds": [str(title)],
            }
        },
    )
    assert narrow.json()["memberCount"] == 1
    assert emails(world, group["id"]) == {"b@x.internal"}
    static_only = world.client.post(f"/user-groups/{group['id']}/members", json={"add": [EMAIL]})
    assert static_only.json()["code"] == "GROUP_NOT_STATIC"
    assert other


def test_delete_blocked_while_used(world: World, admin: uuid.UUID) -> None:
    group = world.client.post("/user-groups", json={"name": "Đội", "type": "STATIC"}).json()
    course = world.course("An toàn")
    assignment = world.insert(
        "learning.course_assignments",
        course_id=course,
        target="GROUP",
        group_id=group["id"],
        assigned_by=admin,
    )
    detail = world.get(f"/user-groups/{group['id']}")
    assert detail["usage"] == {"courses": 1, "exams": 0}
    assert detail["usedBy"] == [{"kind": "COURSE", "id": str(course), "title": "An toàn"}]
    blocked = world.client.delete(f"/user-groups/{group['id']}")
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "GROUP_IN_USE"
    world.execute(
        "UPDATE learning.course_assignments SET is_active = false, deactivated_at = now() "
        "WHERE id = :a",
        a=assignment,
    )
    assert world.client.delete(f"/user-groups/{group['id']}").status_code == 204
    assert world.client.get(f"/user-groups/{group['id']}").status_code == 404
    assert world.get("/user-groups") == []
    # The name is free again.
    assert (
        world.client.post("/user-groups", json={"name": "Đội", "type": "STATIC"}).status_code == 201
    )


def test_instructors_read_admins_write(world: World) -> None:
    with_role(world, world.instructor, "INSTRUCTOR")
    sign_in(world, "gv@x.internal")
    assert world.client.get("/user-groups").status_code == 200
    assert (
        world.client.post("/user-groups", json={"name": "X", "type": "STATIC"}).status_code == 403
    )
    sign_in(world, EMAIL)
    assert world.client.get("/user-groups").status_code == 403
