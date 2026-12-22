"""UC-22 managing users (Admin): list, create, edit, roles, disable, password reset."""

from __future__ import annotations

import uuid

from course_world import EMAIL, PASSWORD, World, sign_in, with_role
from sqlalchemy import text

NEW_PASSWORD = "mua-xuan-tren-doi-che"


def audit_actions(world: World, entity_id: uuid.UUID) -> list[str]:
    with world.engine.connect() as conn:
        return list(
            conn.scalars(
                text("SELECT action FROM ops.audit_logs WHERE entity_id = :e ORDER BY created_at"),
                {"e": entity_id},
            )
        )


def test_only_admins_manage_users(world: World) -> None:
    assert world.client.get("/users").status_code == 403
    assert world.client.get(f"/users/{world.learner}").status_code == 403
    with_role(world, world.instructor, "TRAINING_MANAGER")
    sign_in(world, "gv@x.internal")
    assert world.client.get("/users").status_code == 403
    # Job titles are read by the other spaces too.
    assert world.client.get("/job-titles").status_code == 200


def test_list_filters_and_counts(world: World, admin: uuid.UUID) -> None:
    sales = world.insert("core.job_titles", code="CVKD", name="Chuyên viên kinh doanh")
    world.execute("UPDATE core.users SET job_title_id = :j WHERE id = :u", j=sales, u=world.learner)
    gone = world.user("cu@x.internal", "Nhân Viên Cũ", status="DISABLED")
    with_role(world, world.instructor, "INSTRUCTOR")

    page = world.get("/users")
    assert page["counts"] == {"all": 4, "active": 3, "disabled": 1, "noDepartment": 2}
    assert page["totalCount"] == 4
    assert page["items"][0]["fullName"] == "Nhân Viên Cũ"  # newest first
    row = next(r for r in page["items"] if r["id"] == str(world.learner))
    assert row["departmentName"] == "Kinh doanh Hà Nội"
    assert row["jobTitleName"] == "Chuyên viên kinh doanh"
    assert row["roles"] == []

    assert [r["id"] for r in world.get("/users", status="DISABLED")["items"]] == [str(gone)]
    assert world.get("/users", status="DISABLED")["totalCount"] == 1
    assert [r["email"] for r in world.get("/users", q="minh anh")["items"]] == [EMAIL]
    assert [r["email"] for r in world.get("/users", role="INSTRUCTOR")["items"]] == [
        "gv@x.internal"
    ]
    learners = {r["email"] for r in world.get("/users", role="LEARNER")["items"]}
    assert learners == {EMAIL, "cu@x.internal"}
    assert len(world.get("/users", departmentId=str(world.sales_hn))["items"]) == 1
    assert len(world.get("/users", jobTitleId=str(sales))["items"]) == 1

    first = world.get("/users", limit=2)
    assert first["page"]["hasMore"] is True
    second = world.get("/users", limit=2, cursor=first["page"]["nextCursor"])
    ids = {r["id"] for r in first["items"]} | {r["id"] for r in second["items"]}
    assert len(ids) == 4


def test_create_user_then_first_login(world: World, admin: uuid.UUID) -> None:
    body = {
        "fullName": "  Vũ Thanh Tùng ",
        "email": "Tung.Vu@x.internal",
        "employeeCode": "nv0811",
        "departmentId": str(world.it),
        "password": NEW_PASSWORD,
        "roles": ["INSTRUCTOR"],
    }
    res = world.client.post("/users", json=body)
    assert res.status_code == 201, res.text
    user = res.json()
    assert user["fullName"] == "Vũ Thanh Tùng"
    assert user["email"] == "tung.vu@x.internal"
    assert user["employeeCode"] == "NV0811"
    assert user["roles"] == ["INSTRUCTOR"]
    assert user["mustChangePassword"] is True
    assert user["learning"]["active"] == 0
    assert audit_actions(world, uuid.UUID(user["id"])) == ["user.create"]

    again = world.client.post("/users", json={**body, "employeeCode": None})
    assert again.status_code == 409
    assert again.json()["code"] == "EMAIL_TAKEN"
    code = world.client.post("/users", json={**body, "email": "khac@x.internal"})
    assert code.json()["code"] == "EMPLOYEE_CODE_TAKEN"
    weak = world.client.post(
        "/users", json={**body, "email": "yeu@x.internal", "employeeCode": None, "password": "x"}
    )
    assert weak.status_code == 422
    assert weak.json()["code"] == "WEAK_PASSWORD"
    world.execute("UPDATE core.departments SET is_active = false WHERE id = :d", d=world.sales)
    stopped = world.client.post(
        "/users",
        json={
            **body,
            "email": "moi@x.internal",
            "employeeCode": None,
            "departmentId": str(world.sales),
        },
    )
    assert stopped.json()["code"] == "UNKNOWN_DEPARTMENT"

    login = sign_in(world, "tung.vu@x.internal", NEW_PASSWORD)
    assert login.json()["mustChangePassword"] is True


def test_update_user(world: World, admin: uuid.UUID) -> None:
    res = world.client.patch(
        f"/users/{world.learner}",
        json={"fullName": "Nguyễn Minh Anh B", "departmentId": None, "employeeCode": "nv1"},
    )
    assert res.status_code == 200, res.text
    user = res.json()
    assert user["fullName"] == "Nguyễn Minh Anh B"
    assert user["departmentId"] is None
    assert user["employeeCode"] == "NV1"
    assert audit_actions(world, world.learner) == ["user.update"]
    # Nothing sent, nothing changed, nothing logged.
    assert world.client.patch(f"/users/{world.learner}", json={}).status_code == 200
    assert audit_actions(world, world.learner) == ["user.update"]

    taken = world.client.patch(f"/users/{world.learner}", json={"email": "gv@x.internal"})
    assert taken.status_code == 409
    assert world.client.patch(f"/users/{uuid.uuid4()}", json={}).status_code == 404
    assert world.client.patch(f"/users/{world.learner}", json={"fullName": None}).status_code == 400


def test_roles_take_effect_and_keep_one_admin(world: World, admin: uuid.UUID) -> None:
    res = world.client.put(
        f"/users/{world.instructor}/roles", json={"roles": ["TRAINING_MANAGER", "INSTRUCTOR"]}
    )
    assert res.status_code == 200, res.text
    assert res.json()["roles"] == ["INSTRUCTOR", "TRAINING_MANAGER"]

    # The instructor signs in, then loses the role: the old token stops at once.
    sign_in(world, "gv@x.internal")
    assert world.client.get("/authoring/courses").status_code == 200
    token = world.client.headers["Authorization"]
    sign_in(world, "admin@x.internal")
    assert (
        world.client.put(f"/users/{world.instructor}/roles", json={"roles": []}).status_code == 200
    )
    world.client.headers["Authorization"] = token
    assert world.client.get("/authoring/courses").status_code == 401

    sign_in(world, "admin@x.internal")
    last = world.client.put(f"/users/{admin}/roles", json={"roles": []})
    assert last.status_code == 409
    assert last.json()["code"] == "LAST_ADMIN"
    world.client.put(f"/users/{world.learner}/roles", json={"roles": ["ADMIN"]})
    assert world.client.put(f"/users/{admin}/roles", json={"roles": []}).status_code == 200
    assert "user.roles" in audit_actions(world, world.instructor)


def test_disable_and_enable(world: World, admin: uuid.UUID) -> None:
    world.client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
    res = world.client.post(f"/users/{world.learner}/disable", json={"reason": "Nghỉ việc"})
    assert res.status_code == 200, res.text
    user = res.json()
    assert user["status"] == "DISABLED"
    assert user["disabledReason"] == "Nghỉ việc"
    assert user["activeSessions"] == 0
    assert sign_in(world, EMAIL).status_code == 403

    sign_in(world, "admin@x.internal")
    enabled = world.client.post(f"/users/{world.learner}/enable")
    assert enabled.json()["status"] == "ACTIVE"
    assert enabled.json()["disabledReason"] is None
    assert audit_actions(world, world.learner) == ["user.disable", "user.enable"]

    myself = world.client.post(f"/users/{admin}/disable", json={"reason": "x"})
    assert myself.json()["code"] == "CANNOT_DISABLE_SELF"
    other_admin = world.user("admin2@x.internal", "Admin Hai")
    with_role(world, other_admin, "ADMIN")
    sign_in(world, "admin2@x.internal")
    assert world.client.post(f"/users/{admin}/disable", json={"reason": "x"}).status_code == 200
    sign_in(world, "admin2@x.internal")
    assert world.client.post(f"/users/{admin}/enable").status_code == 200
    blank = world.client.post(f"/users/{world.learner}/disable", json={"reason": " "})
    assert blank.status_code == 400


def test_password_reset(world: World, admin: uuid.UUID) -> None:
    for _ in range(5):
        world.client.post("/auth/login", json={"email": EMAIL, "password": "sai-mat-khau-roi"})
    sign_in(world, "admin@x.internal")
    weak = world.client.post(f"/users/{world.learner}/password-reset", json={"password": "abc"})
    assert weak.status_code == 422
    res = world.client.post(
        f"/users/{world.learner}/password-reset", json={"password": NEW_PASSWORD}
    )
    assert res.status_code == 204, res.text
    # The login lock is gone and the new password must be changed.
    login = sign_in(world, EMAIL, NEW_PASSWORD)
    assert login.status_code == 200
    assert login.json()["mustChangePassword"] is True
    assert sign_in(world, EMAIL).status_code == 401
    assert audit_actions(world, world.learner) == ["user.password_reset"]


def test_user_detail_learning(world: World, admin: uuid.UUID) -> None:
    course = world.course("An toàn thông tin")
    other = world.course("Kỹ năng")
    world.enroll(course, type="ASSIGNED", due_date="2020-01-01")
    world.enroll(other, status="COMPLETED", completed_at="2026-11-01T00:00:00Z")
    user = world.get(f"/users/{world.learner}")
    assert user["learning"] == {
        "active": 1,
        "activeAssigned": 1,
        "completed": 1,
        "overdue": 1,
        "certificates": 0,
    }
    assert world.client.get(f"/users/{uuid.uuid4()}").status_code == 404
