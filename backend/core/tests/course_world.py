"""Rows and a signed-in learner for the course API tests. The ``world`` fixture is in conftest."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine

from xlearn_core.modules.auth.passwords import hash_password
from xlearn_shared.ids import uuid7

PASSWORD = "con-meo-tren-mai-nha"
EMAIL = "minh.anh@x.internal"


class World:
    """Inserts rows as the owner and calls the API as one learner."""

    def __init__(self, engine: Engine, client: TestClient) -> None:
        self.engine = engine
        self.client = client
        self.sales = self.insert("core.departments", code="KD", name="Khối Kinh doanh")
        self.sales_hn = self.insert(
            "core.departments", code="KD-HN", name="Kinh doanh Hà Nội", parent_id=self.sales
        )
        self.it = self.insert("core.departments", code="CNTT", name="CNTT")
        self.learner = self.user(EMAIL, "Nguyễn Minh Anh", department_id=self.sales_hn)
        self.instructor = self.user("gv@x.internal", "Trần Giảng Viên")
        self.soft = self.insert("content.categories", name="Kỹ năng mềm", slug="ky-nang-mem")
        self.talk = self.insert(
            "content.categories", name="Giao tiếp", slug="giao-tiep", parent_id=self.soft
        )
        self.tech = self.insert("content.categories", name="Kỹ thuật", slug="ky-thuat")
        res = client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
        client.headers["Authorization"] = f"Bearer {res.json()['accessToken']}"
        self.n = 0

    def insert(self, table: str, **values: Any) -> uuid.UUID:
        values.setdefault("id", uuid7())
        columns = ", ".join(values)
        params = ", ".join(f":{c}" for c in values)
        with self.engine.begin() as conn:
            conn.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({params})"), values)
        id_: uuid.UUID = values["id"]
        return id_

    def execute(self, sql: str, **params: Any) -> None:
        with self.engine.begin() as conn:
            conn.execute(text(sql), params)

    def user(self, email: str, name: str, **values: Any) -> uuid.UUID:
        return self.insert(
            "core.users",
            email=email,
            full_name=name,
            password_hash=hash_password(PASSWORD, rounds=4),
            must_change_password=False,
            source="MANUAL",
            **values,
        )

    def course(
        self, title: str, *, departments: tuple[uuid.UUID, ...] = (), **values: Any
    ) -> uuid.UUID:
        """Published and open to the whole company unless told otherwise; each new course
        is published a day after the previous one."""
        self.n += 1
        row: dict[str, Any] = {
            "title": title,
            "slug": f"khoa-{self.n}",
            "code": f"K-{self.n}",
            "category_id": self.tech,
            "status": "PUBLISHED",
            "self_enroll_enabled": True,
            "self_enroll_scope": "DEPARTMENTS" if departments else "COMPANY",
            "published_at": f"2026-11-{self.n:02d}T00:00:00Z",
            "created_by": self.instructor,
            **values,
        }
        course_id = self.insert("content.courses", **row)
        for department_id in departments:
            self.execute(
                "INSERT INTO content.course_departments VALUES (:c, :d)",
                c=course_id,
                d=department_id,
            )
        return course_id

    def lessons(self, course_id: uuid.UUID, *statuses: str) -> list[uuid.UUID]:
        module = self.insert(
            "content.modules", course_id=course_id, title="M", position=1, status="PUBLISHED"
        )
        return [
            self.insert(
                "content.lessons",
                course_id=course_id,
                module_id=module,
                title=f"Bài {i}",
                type="TEXT",
                position=i,
                status=status,
            )
            for i, status in enumerate(statuses)
        ]

    def enroll(self, course_id: uuid.UUID, **values: Any) -> uuid.UUID:
        values = {"user_id": self.learner, "type": "SELF", **values}
        return self.insert("learning.enrollments", course_id=course_id, **values)

    def get(self, path: str, **params: Any) -> Any:
        res = self.client.get(path, params=params)
        assert res.status_code == 200, res.text
        return res.json()

    def catalog(self, **params: Any) -> list[str]:
        return [c["title"] for c in self.get("/catalog/courses", **params)["items"]]

    def mine(self, **params: Any) -> list[str]:
        return [e["courseTitle"] for e in self.get("/me/enrollments", **params)["items"]]


def sign_in(world: World, email: str, password: str = PASSWORD) -> Any:
    """Calls the API as ``email`` from now on; returns the login response."""
    world.client.headers.pop("Authorization", None)
    res = world.client.post("/auth/login", json={"email": email, "password": password})
    if res.status_code == 200:
        world.client.headers["Authorization"] = f"Bearer {res.json()['accessToken']}"
    return res


def with_role(world: World, user_id: uuid.UUID, role: str) -> None:
    world.execute(
        "INSERT INTO core.user_roles (user_id, role, granted_by) "
        "VALUES (:u, CAST(:r AS core.app_role), :u)",
        u=user_id,
        r=role,
    )


ADMIN_EMAIL = "admin@x.internal"


def make_admin(world: World) -> uuid.UUID:
    """An admin, signed in."""
    admin_id = world.user(ADMIN_EMAIL, "Lê Thu Hà")
    with_role(world, admin_id, "ADMIN")
    sign_in(world, ADMIN_EMAIL)
    return admin_id
