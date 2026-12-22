"""UC-22 2a: importing users from Excel rows (dry run, then apply)."""

from __future__ import annotations

import uuid
from typing import Any

from course_world import EMAIL, PASSWORD, World, sign_in, with_role
from sqlalchemy import text

INITIAL = "mua-xuan-tren-doi-che"


def rows(world: World) -> list[dict[str, Any]]:
    world.execute(
        "INSERT INTO core.job_titles (id, code, name) VALUES (:i, 'KTV', 'Kế toán viên') "
        "ON CONFLICT DO NOTHING",
        i=uuid.uuid4(),
    )
    return [
        # 2: new
        {
            "rowNo": 2,
            "fullName": "Vũ Thanh Tùng",
            "email": "tung.vu@x.internal",
            "employeeCode": "nv0811",
            "departmentCode": "cntt",
            "jobTitleCode": "KTV",
            "roles": "Learner, Instructor",
            "password": INITIAL,
        },
        # 3: existing, moves department and becomes a training manager (2b)
        {
            "rowNo": 3,
            "email": EMAIL.upper(),
            "departmentCode": "KD",
            "roles": "Quản lý đào tạo",
        },
        # 4: leaves the company (3a)
        {"rowNo": 4, "email": "gv@x.internal", "status": "Nghỉ việc"},
        # 5–8: errors
        {"rowNo": 5, "fullName": "Lý Hải", "email": "ly.hai@x", "password": INITIAL},
        {
            "rowNo": 6,
            "fullName": "Mai Phương",
            "email": "phuong@x.internal",
            "departmentCode": "KD03",
            "password": INITIAL,
        },
        {"rowNo": 7, "fullName": "Không Mật Khẩu", "email": "nopw@x.internal"},
        {"rowNo": 8, "email": "tung.vu@x.internal", "fullName": "Trùng"},
        # 9: nothing changes
        {"rowNo": 9, "email": "admin@x.internal"},
        # 10: admin cannot be given
        {"rowNo": 10, "email": "gv2@x.internal", "fullName": "A", "roles": "Admin"},
    ]


def test_preview_writes_nothing(world: World, admin: uuid.UUID) -> None:
    res = world.client.post("/user-imports/preview", json={"rows": rows(world)})
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["counts"] == {"create": 1, "update": 1, "disable": 1, "unchanged": 1, "error": 5}
    by_row = {r["rowNo"]: r for r in out["rows"]}
    assert by_row[2]["action"] == "CREATE"
    assert by_row[2]["changes"] == ["CNTT · Kế toán viên · Instructor"]
    assert by_row[3]["action"] == "UPDATE"
    assert by_row[3]["changes"] == [
        "Phòng ban: Kinh doanh Hà Nội → Khối Kinh doanh",
        "Vai trò: thêm Quản lý đào tạo",
    ]
    assert by_row[3]["fullName"] == "Nguyễn Minh Anh"
    assert by_row[4]["action"] == "DISABLE"
    assert by_row[5]["error"] == "Email không hợp lệ"
    assert "KD03" in by_row[6]["error"]
    assert by_row[7]["error"] == "Thiếu mật khẩu ban đầu cho tài khoản mới"
    assert by_row[8]["error"] == "Email lặp lại trong tệp"
    assert by_row[9]["action"] == "UNCHANGED"
    assert "Admin" in by_row[10]["error"]
    with world.engine.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM core.users")) == 3


def test_apply(world: World, admin: uuid.UUID) -> None:
    sign_in(world, EMAIL)
    learner_token = world.client.headers["Authorization"]
    sign_in(world, "admin@x.internal")
    res = world.client.post("/user-imports", json={"fileName": "nhan-su.xlsx", "rows": rows(world)})
    assert res.status_code == 200, res.text
    assert res.json() == {"create": 1, "update": 1, "disable": 1, "unchanged": 1, "error": 5}

    tung = world.get("/users", q="tung.vu")["items"][0]
    assert tung["employeeCode"] == "NV0811"
    assert tung["roles"] == ["INSTRUCTOR"]
    assert tung["departmentName"] == "CNTT"
    learner = world.get(f"/users/{world.learner}")
    assert learner["roles"] == ["TRAINING_MANAGER"]
    assert learner["departmentName"] == "Khối Kinh doanh"
    assert world.get(f"/users/{world.instructor}")["status"] == "DISABLED"
    with world.engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT after->>'fileName' FROM ops.audit_logs WHERE action = 'user.import'")
            )
            == "nhan-su.xlsx"
        )
        assert (
            conn.scalar(text("SELECT source FROM core.users WHERE email = 'tung.vu@x.internal'"))
            == "IMPORT"
        )

    # An added role keeps the session; the new account logs in and must change its password.
    world.client.headers["Authorization"] = learner_token
    assert world.client.get("/me").status_code == 200
    login = sign_in(world, "tung.vu@x.internal", INITIAL)
    assert login.json()["mustChangePassword"] is True

    # The same file again: nothing left to do but the errors.
    sign_in(world, "admin@x.internal")
    again = world.client.post("/user-imports/preview", json={"rows": rows(world)[:4]})
    assert [r["action"] for r in again.json()["rows"]] == [
        "UNCHANGED",
        "UNCHANGED",
        "UNCHANGED",
        "ERROR",
    ]


def test_import_removes_teaching_roles_and_reenables(world: World, admin: uuid.UUID) -> None:
    with_role(world, world.learner, "INSTRUCTOR")
    world.execute(
        "UPDATE core.users SET status = 'DISABLED', disabled_reason = 'x' WHERE id = :u",
        u=world.learner,
    )
    body = {"rows": [{"rowNo": 2, "email": EMAIL, "roles": "Learner"}]}
    preview = world.client.post("/user-imports/preview", json=body).json()
    assert preview["rows"][0]["changes"] == ["Kích hoạt lại tài khoản", "Vai trò: gỡ Instructor"]
    assert world.client.post("/user-imports", json=body).status_code == 200
    learner = world.get(f"/users/{world.learner}")
    assert learner["status"] == "ACTIVE"
    assert learner["roles"] == []
    assert sign_in(world, EMAIL, PASSWORD).status_code == 200


def test_only_admin_imports(world: World) -> None:
    body = {"rows": [{"rowNo": 2, "email": "a@x.internal"}]}
    assert world.client.post("/user-imports/preview", json=body).status_code == 403
    assert world.client.post("/user-imports", json=body).status_code == 403
