"""UC-02 against PostgreSQL: course catalog and my courses."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine

from xlearn_core.common.due import today_in_vietnam
from xlearn_core.main import app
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


@pytest.fixture
def world(db: Engine) -> Iterator[World]:
    with TestClient(app, base_url="https://testserver") as client:
        yield World(db, client)


# --- Catalog -----------------------------------------------------------------------


def test_lists_need_login(db: Engine) -> None:
    with TestClient(app, base_url="https://testserver") as client:
        for path in ("/catalog/courses", "/categories", "/me/enrollments"):
            assert client.get(path).status_code == 401


def test_catalog_shows_only_published_self_enroll_courses(world: World) -> None:
    world.course("Mở")
    world.course("Nháp", status="DRAFT")
    world.course("Lưu trữ", status="ARCHIVED")
    world.course("Chỉ định", self_enroll_enabled=False)
    assert world.catalog() == ["Mở"]


def test_me_has_the_department_name(world: World) -> None:
    assert world.get("/me")["departmentName"] == "Kinh doanh Hà Nội"
    world.execute("UPDATE core.users SET department_id = NULL")
    assert world.get("/me")["departmentName"] is None


def test_catalog_department_scope_includes_sub_departments(world: World) -> None:
    world.course("Khối cha", departments=(world.sales,))
    world.course("Phòng mình", departments=(world.sales_hn,))
    world.course("Phòng khác", departments=(world.it,))
    assert world.catalog() == ["Phòng mình", "Khối cha"]

    # A parent department does not see what is meant for its child.
    world.execute("UPDATE core.users SET department_id = :d", d=world.sales)
    assert world.catalog() == ["Khối cha"]
    world.execute("UPDATE core.users SET department_id = NULL")
    assert world.catalog() == []


def test_catalog_card(world: World) -> None:
    course = world.course("Excel", estimated_minutes=90, level="ADVANCED")
    world.lessons(course, "PUBLISHED", "PUBLISHED", "DRAFT")
    second = world.user("gv2@x.internal", "Lê Trợ Giảng")
    for user, owner in ((second, False), (world.instructor, True)):
        world.execute(
            "INSERT INTO content.course_instructors (course_id, user_id, is_owner, assigned_by)"
            " VALUES (:c, :u, :o, :u)",
            c=course,
            u=user,
            o=owner,
        )
    card = world.get("/catalog/courses")["items"][0]
    assert card["lessonCount"] == 2
    assert card["instructorNames"] == ["Trần Giảng Viên", "Lê Trợ Giảng"]
    assert (card["level"], card["estimatedMinutes"]) == ("ADVANCED", 90)
    assert (card["enrolled"], card["enrollmentType"], card["progressPct"]) == (False, None, None)

    enrollment = world.enroll(course, type="ASSIGNED", progress_pct=40, due_date="2020-01-31")
    card = world.get("/catalog/courses")["items"][0]
    assert (card["enrolled"], card["enrollmentType"]) == (True, "ASSIGNED")
    assert (card["progressPct"], card["dueDate"]) == (40, "2020-01-31")
    assert card["dueState"] == "OVERDUE"

    # Removed from the course: still listed, but no longer marked as joined.
    world.execute("UPDATE learning.enrollments SET status = 'REMOVED' WHERE id = :e", e=enrollment)
    assert world.get("/catalog/courses")["items"][0]["enrolled"] is False


def test_catalog_does_not_show_other_learners_progress(world: World) -> None:
    course = world.course("Excel")
    world.enroll(course, user_id=world.instructor, progress_pct=80)
    body = world.get("/catalog/courses")
    assert body["totalCount"] == 1
    assert body["items"][0]["enrolled"] is False


def test_catalog_filters(world: World) -> None:
    world.course("Cha", category_id=world.soft, estimated_minutes=30)
    world.course("Con", category_id=world.talk, estimated_minutes=60, level="ADVANCED")
    world.course("Khác", category_id=world.tech)  # no estimated time
    assert world.catalog(categoryId=world.soft) == ["Con", "Cha"]
    assert world.catalog(categoryId=world.talk) == ["Con"]
    assert world.catalog(level="ADVANCED") == ["Con"]
    assert world.catalog(maxMinutes=30) == ["Cha"]
    assert world.catalog(categoryId=world.tech, level="ADVANCED") == []


def test_catalog_search_ignores_accents_and_case(world: World) -> None:
    world.course("An toàn & vệ sinh lao động")
    world.course("Đàm phán")
    world.course("Giảm giá 100%")
    assert world.catalog(q="an toan LAO dong") == ["An toàn & vệ sinh lao động"]
    assert world.catalog(q="dam phan") == ["Đàm phán"]
    # Decomposed input, as some keyboards send it.
    assert world.catalog(q="Đàm") == ["Đàm phán"]
    assert world.catalog(q="%") == ["Giảm giá 100%"]
    assert world.catalog(q="_") == []
    assert len(world.catalog(q="   ")) == 3


def test_catalog_search_ranks_title_then_tag_then_rest(world: World) -> None:
    world.course("Excel cho người mới")
    assigned = world.course("Excel nâng cao")
    tagged = world.course("Bảng tính")
    world.course("Báo cáo", short_description="Làm báo cáo bằng Excel")
    world.course("Không liên quan")
    world.course("Excel mới nhất")
    tag = world.insert("content.tags", name="excel")
    world.execute("INSERT INTO content.course_tags VALUES (:c, :t)", c=tagged, t=tag)
    world.enroll(assigned, type="ASSIGNED")
    expected = [
        "Excel nâng cao",
        "Excel mới nhất",
        "Excel cho người mới",
        "Bảng tính",
        "Báo cáo",
    ]
    assert world.catalog(q="excel") == expected
    assert _walk(world, "/catalog/courses", "title", q="excel") == expected


def test_search_matches_instructor_name(world: World) -> None:
    course = world.course("Excel")
    world.execute(
        "INSERT INTO content.course_instructors (course_id, user_id, assigned_by)"
        " VALUES (:c, :u, :u)",
        c=course,
        u=world.instructor,
    )
    assert world.catalog(q="giang vien") == ["Excel"]


def _walk(world: World, path: str, key: str, **params: Any) -> list[str]:
    """Titles over all pages of 2, following nextCursor."""
    titles: list[str] = []
    cursor: str | None = None
    for _ in range(20):
        body = world.get(path, limit=2, **params, **({"cursor": cursor} if cursor else {}))
        titles += [item[key] for item in body["items"]]
        cursor = body["page"]["nextCursor"]
        assert body["page"]["hasMore"] is (cursor is not None)
        if not cursor:
            return titles
    raise AssertionError("pagination does not end")


def test_catalog_pages(world: World) -> None:
    # Same published_at: the id breaks the tie.
    for i in range(5):
        world.course(f"Khóa {i}", published_at="2026-11-01T00:00:00Z")
    first = world.get("/catalog/courses", limit=2)
    assert (len(first["items"]), first["totalCount"]) == (2, 5)
    assert _walk(world, "/catalog/courses", "title") == [f"Khóa {i}" for i in (4, 3, 2, 1, 0)]


@pytest.mark.parametrize("cursor", ["khong-phai-cursor", "W10", "é", "WzEsMiwzXQ", "a"])
def test_bad_cursor_is_400(world: World, cursor: str) -> None:
    for path in ("/catalog/courses", "/me/enrollments"):
        res = world.client.get(path, params={"cursor": cursor})
        assert res.status_code == 400
        assert res.json()["errors"][0]["code"] == "INVALID_CURSOR"


def test_bad_filters_are_400(world: World) -> None:
    for params in ({"limit": 101}, {"level": "EASY"}, {"maxMinutes": 0}, {"categoryId": "x"}):
        assert world.client.get("/catalog/courses", params=params).status_code == 400
    assert world.client.get("/me/enrollments", params={"status": "REMOVED"}).status_code == 400


def test_categories(world: World) -> None:
    by_name = {c["name"]: c for c in world.get("/categories")}
    assert set(by_name) == {"Kỹ năng mềm", "Giao tiếp", "Kỹ thuật"}
    assert by_name["Giao tiếp"]["parentId"] == str(world.soft)
    assert by_name["Kỹ thuật"]["parentId"] is None


# --- My courses --------------------------------------------------------------------


def test_my_enrollments_only_mine_and_not_removed(world: World) -> None:
    world.enroll(world.course("Của tôi"))
    world.enroll(world.course("Đã gỡ"), status="REMOVED")
    world.enroll(world.course("Của người khác"), user_id=world.instructor)
    # Assigned to a course closed to self-enrolment: here, not in the catalog.
    world.enroll(world.course("Chỉ định", self_enroll_enabled=False), type="ASSIGNED")
    assert sorted(world.mine()) == ["Chỉ định", "Của tôi"]


def test_my_enrollments_row(world: World) -> None:
    course = world.course("Excel")
    lessons = world.lessons(course, "PUBLISHED", "PUBLISHED", "PUBLISHED", "ARCHIVED")
    enrollment = world.enroll(course, progress_pct=33.33, last_lesson_id=lessons[0])
    for lesson, status in (
        (lessons[0], "COMPLETED"),
        (lessons[1], "IN_PROGRESS"),
        (lessons[3], "COMPLETED"),  # archived since: not counted
    ):
        world.execute(
            "INSERT INTO learning.lesson_progress (user_id, lesson_id, enrollment_id, status)"
            " VALUES (:u, :l, :e, CAST(:s AS learning.progress_status))",
            u=world.learner,
            l=lesson,
            e=enrollment,
            s=status,
        )
    row = world.get("/me/enrollments")["items"][0]
    assert (row["completedLessonCount"], row["lessonCount"]) == (1, 3)
    assert (row["progressPct"], row["learningStatus"]) == (33.33, "IN_PROGRESS")
    assert (row["courseSlug"], row["dueState"]) == ("khoa-1", "NONE")


def test_my_enrollments_status_tabs(world: World) -> None:
    opened = world.course("Mới mở bài")
    lesson = world.lessons(opened, "PUBLISHED")[0]
    world.enroll(opened, last_lesson_id=lesson)
    world.enroll(world.course("Đang học"), progress_pct=50, type="ASSIGNED")
    world.enroll(world.course("Chưa học"))
    world.enroll(world.course("Xong"), progress_pct=100, status="COMPLETED")

    assert sorted(world.mine(status="IN_PROGRESS")) == ["Mới mở bài", "Đang học"]
    assert world.mine(status="NOT_STARTED") == ["Chưa học"]
    body = world.get("/me/enrollments", status="COMPLETED")
    assert [e["courseTitle"] for e in body["items"]] == ["Xong"]
    assert body["totalCount"] == 1
    # The counts are for the tabs: they do not depend on the open tab…
    assert body["counts"] == {"all": 4, "notStarted": 1, "inProgress": 2, "completed": 1}
    # …but they do follow the other filters.
    body = world.get("/me/enrollments", type="ASSIGNED")
    assert body["counts"] == {"all": 1, "notStarted": 0, "inProgress": 1, "completed": 0}
    assert world.mine(q="chua hoc") == ["Chưa học"]


def test_my_enrollments_order_and_due_state(world: World) -> None:
    today = today_in_vietnam()

    def due(days: int) -> str:
        return (today + timedelta(days=days)).isoformat()

    def add(title: str, accessed: str, **values: Any) -> None:
        world.enroll(world.course(title), last_accessed_at=f"2026-11-{accessed}", **values)

    add("Học lâu rồi", "01")
    add("Học gần đây", "20")
    add("Còn 8 ngày", "10", due_date=due(8))
    add("Còn 7 ngày", "02", due_date=due(7))
    add("Hôm nay", "03", due_date=due(0))
    add("Quá hạn", "01", due_date=due(-1))
    add("Xong trễ", "15", due_date=due(-1), status="COMPLETED", progress_pct=100)

    expected = [
        ("Quá hạn", "OVERDUE"),
        ("Hôm nay", "DUE_SOON"),
        ("Còn 7 ngày", "DUE_SOON"),
        ("Học gần đây", "NONE"),
        ("Xong trễ", "NONE"),
        ("Còn 8 ngày", "NONE"),
        ("Học lâu rồi", "NONE"),
    ]
    items = world.get("/me/enrollments")["items"]
    assert [(e["courseTitle"], e["dueState"]) for e in items] == expected
    assert _walk(world, "/me/enrollments", "courseTitle") == [title for title, _ in expected]
