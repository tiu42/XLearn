"""UC-22 step 1: departments (a tree) and job titles, managed by the admin."""

from __future__ import annotations

import uuid

from course_world import World


def test_only_admin_changes_them(world: World) -> None:
    assert world.client.post("/departments", json={"code": "X", "name": "X"}).status_code == 403
    assert world.client.patch(f"/departments/{world.it}", json={"name": "Y"}).status_code == 403
    assert world.client.post("/job-titles", json={"code": "X", "name": "X"}).status_code == 403


def test_departments(world: World, admin: uuid.UUID) -> None:
    res = world.client.post(
        "/departments",
        json={"code": "kd-hcm", "name": "Kinh doanh HCM", "parentId": str(world.sales)},
    )
    assert res.status_code == 201, res.text
    hcm = res.json()
    assert hcm["code"] == "KD-HCM"
    assert hcm["parentId"] == str(world.sales)
    assert hcm["userCount"] == 0
    taken = world.client.post("/departments", json={"code": "cntt", "name": "Trùng"})
    assert taken.status_code == 409
    assert taken.json()["code"] == "DEPARTMENT_CODE_TAKEN"
    unknown = world.client.post(
        "/departments", json={"code": "Z", "name": "Z", "parentId": str(uuid.uuid4())}
    )
    assert unknown.json()["code"] == "UNKNOWN_DEPARTMENT"

    listed = {d["code"]: d for d in world.get("/departments")}
    assert listed["KD"]["childCount"] == 2

    # Moving a department under one of its own is refused.
    cycle = world.client.patch(f"/departments/{world.sales}", json={"parentId": hcm["id"]})
    assert cycle.status_code == 422
    assert cycle.json()["code"] == "DEPARTMENT_CYCLE"
    moved = world.client.patch(f"/departments/{hcm['id']}", json={"parentId": None, "name": "HCM"})
    assert moved.json()["parentId"] is None
    assert moved.json()["name"] == "HCM"

    # 1a: a department with people, or with active departments below, cannot be stopped.
    busy = world.client.patch(f"/departments/{world.sales_hn}", json={"isActive": False})
    assert busy.status_code == 409
    assert busy.json()["code"] == "DEPARTMENT_IN_USE"
    assert busy.json()["userCount"] == 1
    parent = world.client.patch(f"/departments/{world.sales}", json={"isActive": False})
    assert parent.json()["childCount"] == 1
    stopped = world.client.patch(f"/departments/{hcm['id']}", json={"isActive": False})
    assert stopped.status_code == 200
    assert stopped.json()["isActive"] is False
    assert hcm["id"] not in {d["id"] for d in world.get("/departments")}
    assert hcm["id"] in {d["id"] for d in world.get("/departments", includeInactive="true")}
    assert world.client.patch(f"/departments/{uuid.uuid4()}", json={}).status_code == 404


def test_job_titles(world: World, admin: uuid.UUID) -> None:
    res = world.client.post("/job-titles", json={"code": "ktv", "name": "Kế toán viên"})
    assert res.status_code == 201, res.text
    ktv = res.json()
    assert ktv["code"] == "KTV"
    assert world.client.post("/job-titles", json={"code": "KTV", "name": "x"}).status_code == 409
    bad = world.client.post("/job-titles", json={"code": "có dấu", "name": "x"})
    assert bad.status_code == 400

    world.execute(
        "UPDATE core.users SET job_title_id = :j WHERE id = :u", j=ktv["id"], u=world.learner
    )
    busy = world.client.patch(f"/job-titles/{ktv['id']}", json={"isActive": False})
    assert busy.status_code == 409
    assert busy.json()["code"] == "JOB_TITLE_IN_USE"
    world.execute("UPDATE core.users SET job_title_id = NULL WHERE id = :u", u=world.learner)
    renamed = world.client.patch(
        f"/job-titles/{ktv['id']}", json={"name": "Kế toán", "isActive": False}
    )
    assert renamed.json() == {**ktv, "name": "Kế toán", "isActive": False, "userCount": 0}
    assert world.get("/job-titles") == []
    with world.engine.connect() as conn:
        from sqlalchemy import text

        actions = list(conn.scalars(text("SELECT action FROM ops.audit_logs ORDER BY created_at")))
    assert actions == ["job_title.create", "job_title.update"]
