"""UC-15 managing courses (list, create, edit, cover, archive, delete) against PostgreSQL."""

from __future__ import annotations

import io
import uuid
from typing import Any

import pytest
from course_world import PASSWORD, World
from PIL import Image

from xlearn_core.common import storage
from xlearn_core.modules.courses.authoring import slugify


def sign_in(world: World, email: str) -> None:
    world.client.headers.pop("Authorization", None)
    res = world.client.post("/auth/login", json={"email": email, "password": PASSWORD})
    world.client.headers["Authorization"] = f"Bearer {res.json()['accessToken']}"


def with_role(world: World, user_id: uuid.UUID, role: str) -> None:
    world.execute(
        "INSERT INTO core.user_roles (user_id, role, granted_by) "
        "VALUES (:u, CAST(:r AS core.app_role), :u)",
        u=user_id,
        r=role,
    )


def teaches(world: World, course_id: uuid.UUID) -> uuid.UUID:
    world.execute(
        "INSERT INTO content.course_instructors (course_id, user_id, is_owner, assigned_by) "
        "VALUES (:c, :u, true, :u)",
        c=course_id,
        u=world.instructor,
    )
    return course_id


@pytest.fixture
def teach(world: World) -> World:
    """The world, signed in as its instructor."""
    with_role(world, world.instructor, "TRAINING_MANAGER")
    sign_in(world, "gv@x.internal")
    return world


def create(world: World, **values: Any) -> Any:
    body = {"title": "Khóa mới", "categoryId": str(world.tech), **values}
    return world.client.post("/courses", json=body)


def patch(world: World, course: Any, etag: str | None = None, **values: Any) -> Any:
    if etag is None:
        etag = world.client.get(f"/authoring/courses/{course}").headers["ETag"]
    return world.client.patch(f"/courses/{course}", json=values, headers={"If-Match": etag})


def titles(world: World, **params: Any) -> list[str]:
    return [c["title"] for c in world.get("/authoring/courses", **params)["items"]]


def image(width: int = 1600, height: int = 1000, fmt: str = "PNG", color: str = "red") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), color).save(out, fmt)
    return out.getvalue()


# ---------- Who may


def test_roles(world: World) -> None:
    course = world.course("A")
    calls = [
        ("GET", "/authoring/courses"),
        ("GET", f"/authoring/courses/{course}"),
        ("GET", f"/authoring/courses/{course}/preview"),
        ("GET", "/departments"),
        ("DELETE", f"/courses/{course}"),
        ("DELETE", f"/courses/{course}/cover"),
        ("PUT", f"/courses/{course}/cover"),
        ("POST", f"/courses/{course}/archive"),
        ("POST", f"/courses/{course}/unarchive"),
    ]
    assert create(world).status_code == 403  # a learner
    for method, path in calls:
        assert world.client.request(method, path).status_code == 403, path
    world.client.headers.pop("Authorization")
    for method, path in calls:
        assert world.client.request(method, path).status_code == 401, path


def test_only_own_courses_unless_admin(teach: World) -> None:
    mine, other = teaches(teach, teach.course("Của tôi")), teach.course("Của người khác")
    assert titles(teach) == ["Của tôi"]
    assert teach.client.get(f"/authoring/courses/{mine}").status_code == 200
    assert teach.client.get(f"/authoring/courses/{other}").status_code == 404
    assert patch(teach, other, etag='"x"', title="Đổi").status_code == 404
    for method, path in (("DELETE", ""), ("POST", "/archive"), ("DELETE", "/cover")):
        assert teach.client.request(method, f"/courses/{other}{path}").status_code == 404

    with_role(teach, teach.learner, "ADMIN")
    sign_in(teach, "minh.anh@x.internal")
    assert set(titles(teach)) == {"Của tôi", "Của người khác"}
    assert patch(teach, other, title="Admin sửa").status_code == 200


# ---------- Creating


def test_create_minimal(teach: World) -> None:
    res = create(teach, title="  Bảo mật & Đào tạo  ")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["title"] == "Bảo mật & Đào tạo"
    assert body["slug"] == "bao-mat-dao-tao"
    assert body["code"] == "K0001"
    assert body["status"] == "DRAFT"
    assert body["level"] == "BASIC"
    assert body["completionRule"] == "ALL_LESSONS"
    assert body["selfEnrollEnabled"] is False
    assert body["canDelete"] is True
    assert [i["fullName"] for i in body["instructors"]] == ["Trần Giảng Viên"]
    read = teach.client.get(f"/authoring/courses/{body['id']}")
    assert read.json() == body
    assert read.headers["ETag"] == res.headers["ETag"]
    # Learners see nothing of a draft.
    assert teach.client.get("/course-slugs/bao-mat-dao-tao").status_code == 404


def test_create_with_everything(teach: World) -> None:
    res = create(
        teach,
        code="attt-101",
        shortDescription="Ngắn",
        description="Dài",
        level="ADVANCED",
        estimatedMinutes=130,
        selfEnrollEnabled=True,
        selfEnrollScope="DEPARTMENTS",
        departmentIds=[str(teach.it), str(teach.it), str(teach.sales)],
        issuesCertificate=True,
        certificateValidityMonths=24,
    )
    body = res.json()
    assert res.status_code == 201, res.text
    assert body["code"] == "ATTT-101"
    assert set(body["departmentIds"]) == {str(teach.it), str(teach.sales)}
    assert (body["estimatedMinutes"], body["certificateValidityMonths"]) == (130, 24)


def test_slug_and_code_stay_unique(teach: World) -> None:
    first, second = create(teach).json(), create(teach).json()
    assert (first["slug"], second["slug"]) == ("khoa-moi", "khoa-moi-2")
    assert (first["code"], second["code"]) == ("K0001", "K0002")
    res = create(teach, code="k0001")
    assert (res.status_code, res.json()["code"]) == (409, "COURSE_CODE_TAKEN")


@pytest.mark.parametrize(
    "values",
    [
        {"title": "  a "},
        {"title": "x" * 251},
        {"title": "a\x00bc"},
        {"title": None},
        {"code": "có dấu"},
        {"code": "A"},
        {"level": None},
        {"estimatedMinutes": 0},
        {"certificateValidityMonths": 121},
        {"shortDescription": "x" * 301},
        {"categoryId": str(uuid.uuid4())},
        {"status": "PUBLISHED"},
        {"selfEnrollEnabled": True, "selfEnrollScope": "DEPARTMENTS"},
        {"selfEnrollScope": "DEPARTMENTS", "departmentIds": [str(uuid.uuid4())]},
        {"completionRule": "PASS_EXAM"},
        {"completionRule": "PASS_EXAM", "finalExamId": str(uuid.uuid4())},
    ],
)
def test_create_refuses(teach: World, values: dict[str, Any]) -> None:
    res = create(teach, **values)
    assert (res.status_code, res.json()["code"]) == (400, "VALIDATION_FAILED"), res.text
    assert titles(teach) == []


def test_slugify() -> None:
    assert slugify("Đàm phán: cơ bản!") == "dam-phan-co-ban"
    assert slugify("日本語") == "khoa-hoc"
    assert len(slugify("a" * 250)) == 150


# ---------- Editing


def test_patch_changes_only_what_is_sent(teach: World) -> None:
    course = teaches(teach, teach.course("Cũ", short_description="Ngắn", estimated_minutes=60))
    res = patch(teach, course, title="Mới", shortDescription="", estimatedMinutes=None)
    body = res.json()
    assert res.status_code == 200, res.text
    assert (body["title"], body["shortDescription"], body["estimatedMinutes"]) == (
        "Mới",
        None,
        None,
    )
    assert (body["slug"], body["code"], body["status"]) == ("khoa-1", "K-1", "PUBLISHED")
    # A published course: learners see the change with the next publishing.
    assert body["hasUnpublishedChanges"] is True
    assert teach.catalog() == ["Cũ"]
    assert patch(teach, course, code="K-1").status_code == 200  # its own code
    assert patch(teach, course, level=None).status_code == 400


def test_patch_needs_the_current_etag(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    first = teach.client.get(f"/authoring/courses/{course}").headers["ETag"]
    second = patch(teach, course, etag=first, title="Người thứ nhất").headers["ETag"]
    res = patch(teach, course, etag=first, title="Người thứ hai")
    assert (res.status_code, res.json()["code"]) == (412, "PRECONDITION_FAILED")
    assert teach.get(f"/authoring/courses/{course}")["title"] == "Người thứ nhất"
    assert patch(teach, course, etag=f"W/{second}", title="Xong").status_code == 200
    no_header = teach.client.patch(f"/courses/{course}", json={"title": "Xyz"})
    assert no_header.status_code == 400


def test_departments(teach: World) -> None:
    course = teaches(teach, teach.course("A", departments=(teach.it,)))
    before = teach.client.get(f"/authoring/courses/{course}").headers["ETag"]
    res = patch(teach, course, departmentIds=[str(teach.sales)])
    assert res.json()["departmentIds"] == [str(teach.sales)]
    assert res.headers["ETag"] != before
    assert patch(teach, course, departmentIds=[]).status_code == 400
    # Kept when only something else changes, dropped with the scope.
    assert patch(teach, course, title="Tên khác").json()["departmentIds"] == [str(teach.sales)]
    assert patch(teach, course, selfEnrollScope="COMPANY").json()["departmentIds"] == []


def test_final_exam_must_be_of_the_course(teach: World) -> None:
    course, other = teaches(teach, teach.course("A")), teaches(teach, teach.course("B"))
    exam, elsewhere = (
        teach.insert(
            "exam.exams",
            course_id=c,
            title="Thi",
            duration_minutes=30,
            pass_score_pct=50,
            created_by=teach.instructor,
        )
        for c in (course, other)
    )
    assert patch(teach, course, completionRule="PASS_EXAM").status_code == 400
    both = {"completionRule": "ALL_LESSONS_AND_EXAM"}
    assert patch(teach, course, **both, finalExamId=str(elsewhere)).status_code == 400
    body = patch(teach, course, **both, finalExamId=str(exam)).json()
    assert body["finalExamId"] == str(exam)
    assert [e["id"] for e in body["exams"]] == [str(exam)]
    assert patch(teach, course, completionRule="ALL_LESSONS").json()["finalExamId"] is None


def test_certificate_months_need_a_certificate(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    on = patch(teach, course, issuesCertificate=True, certificateValidityMonths=12).json()
    assert on["certificateValidityMonths"] == 12
    off = patch(teach, course, issuesCertificate=False).json()
    assert off["certificateValidityMonths"] is None


# ---------- List


def test_list_counts_filters_and_stats(teach: World) -> None:
    a = teaches(teach, teach.course("An toàn thông tin", code="ATTT-1", category_id=teach.talk))
    b = teaches(teach, teach.course("Đàm phán", has_unpublished_changes=True))
    teaches(teach, teach.course("Nháp", status="DRAFT", published_at=None))
    old = teaches(teach, teach.course("Cũ", status="ARCHIVED"))
    teach.lessons(a, "PUBLISHED", "DRAFT", "ARCHIVED")
    people = [teach.user(f"u{i}@x.internal", f"U{i}") for i in range(4)]
    teach.enroll(a, user_id=people[0], type="ASSIGNED", status="COMPLETED")
    teach.enroll(a, user_id=people[1], status="ACTIVE")
    teach.enroll(a, user_id=people[2], status="REMOVED")
    teach.enroll(b, user_id=people[3], type="ASSIGNED", status="ACTIVE")
    teach.enroll(old, user_id=people[3], status="ACTIVE")

    page = teach.get("/authoring/courses")
    assert page["counts"] == {
        "all": 4,
        "published": 2,
        "draft": 1,
        "archived": 1,
        "awaitingApproval": 0,
    }
    assert page["stats"] == {
        "publishedCount": 2,
        "unpublishedChangesCount": 1,
        "draftCount": 1,
        "activeLearnerCount": 2,
        "activeAssignedCount": 1,
        "completedPct": 25.0,  # the average of 50 % and 0 %
    }
    row = next(r for r in page["items"] if r["id"] == str(a))
    assert (row["lessonCount"], row["learnerCount"], row["assignedCount"]) == (2, 2, 1)
    assert (row["completedPct"], row["categoryName"]) == (50.0, "Giao tiếp")
    draft = next(r for r in page["items"] if r["status"] == "DRAFT")
    assert (draft["learnerCount"], draft["completedPct"]) == (0, None)

    assert titles(teach, q="dam phan") == ["Đàm phán"]
    assert titles(teach, q="attt") == ["An toàn thông tin"]
    assert titles(teach, categoryId=str(teach.soft)) == ["An toàn thông tin"]
    filtered = teach.get("/authoring/courses", status="DRAFT", q="nháp")
    assert (filtered["totalCount"], filtered["counts"]["all"]) == (1, 1)
    assert filtered["stats"] == page["stats"]


def test_list_pages_newest_change_first(teach: World) -> None:
    courses = [teaches(teach, teach.course(t)) for t in "ABC"]
    for course in courses[1], courses[0]:
        patch(teach, course, level="ADVANCED")
    first = teach.get("/authoring/courses", limit=2)
    assert [c["title"] for c in first["items"]] == ["A", "B"]
    rest = teach.get("/authoring/courses", limit=2, cursor=first["page"]["nextCursor"])
    assert [c["title"] for c in rest["items"]] == ["C"]
    assert rest["page"]["hasMore"] is False


# ---------- Preview


def test_preview_shows_drafts_and_writes_nothing(teach: World) -> None:
    course = teaches(teach, teach.course("A", status="DRAFT", published_at=None))
    teach.lessons(course, "PUBLISHED", "DRAFT", "ARCHIVED")
    page = teach.get(f"/authoring/courses/{course}/preview")
    lessons = [lesson for m in page["modules"] for lesson in m["lessons"]]
    assert [lesson["isDraft"] for lesson in lessons] == [False, True]
    assert (page["lessonCount"], page["enrollment"]) == (2, None)
    assert page["canSelfEnroll"] is page["selfEnrollEnabled"]
    assert all(lesson["progressStatus"] is None for lesson in lessons)
    assert teach.get(f"/authoring/courses/{course}")["learnerCount"] == 0

    # Learners still get the published lessons only, of a published course only.
    assert teach.client.get("/course-slugs/khoa-1").status_code == 404
    teach.execute(
        "UPDATE content.courses SET status = 'PUBLISHED', published_at = now() WHERE id = :c",
        c=course,
    )
    seen = [les for m in teach.get("/course-slugs/khoa-1")["modules"] for les in m["lessons"]]
    assert [lesson["isDraft"] for lesson in seen] == [False]


def test_preview_is_for_who_teaches_the_course(teach: World) -> None:
    """Or for any training manager (22/12/2026)."""
    other = teach.course("Của người khác")
    assert teach.client.get(f"/authoring/courses/{other}/preview").status_code == 200
    with_role(teach, teach.user("gv2@x.internal", "Lê Hai"), "INSTRUCTOR")
    sign_in(teach, "gv2@x.internal")
    assert teach.client.get(f"/authoring/courses/{other}/preview").status_code == 404


# ---------- Archiving and deleting


def test_archive_and_back(teach: World) -> None:
    course = teaches(teach, teach.course("A"))
    assert teach.catalog() == ["A"]
    archived = teach.client.post(f"/courses/{course}/archive")
    assert (archived.status_code, archived.json()["status"]) == (200, "ARCHIVED")
    assert teach.catalog() == []
    assert teach.client.post(f"/courses/{course}/archive").status_code == 200  # again
    back = teach.client.post(f"/courses/{course}/unarchive")
    assert back.json()["status"] == "PUBLISHED"
    assert teach.catalog() == ["A"]

    draft = create(teach).json()["id"]
    for action in ("archive", "unarchive"):
        res = teach.client.post(f"/courses/{draft}/{action}")
        assert (res.status_code, res.json()["code"]) == (409, "COURSE_NOT_PUBLISHED")


def test_delete_is_soft_and_frees_the_code(teach: World) -> None:
    created = create(teach, code="TAM-1").json()
    assert teach.client.delete(f"/courses/{created['id']}").status_code == 204
    assert titles(teach) == []
    assert teach.client.get(f"/authoring/courses/{created['id']}").status_code == 404
    assert teach.client.delete(f"/courses/{created['id']}").status_code == 404
    again = create(teach, code="TAM-1").json()
    assert (again["code"], again["slug"]) == ("TAM-1", "khoa-moi-2")

    published = teaches(teach, teach.course("Đã xuất bản, chưa ai học"))
    assert teach.client.delete(f"/courses/{published}").status_code == 204
    assert teach.catalog() == []
    assert teach.client.get("/course-slugs/khoa-1").status_code == 404
    assert teach.client.post(f"/courses/{published}/enrollments").status_code == 404


@pytest.mark.parametrize("use", ["learner", "removed", "exam"])
def test_delete_refused_once_used(teach: World, use: str) -> None:
    course = teaches(teach, teach.course("A"))
    if use == "exam":
        teach.insert(
            "exam.exams",
            course_id=course,
            title="Thi",
            duration_minutes=30,
            pass_score_pct=50,
            created_by=teach.instructor,
        )
    else:
        teach.enroll(course, status="REMOVED" if use == "removed" else "ACTIVE")
    assert teach.get(f"/authoring/courses/{course}")["canDelete"] is False
    res = teach.client.delete(f"/courses/{course}")
    assert (res.status_code, res.json()["code"]) == (409, "COURSE_IN_USE")
    assert titles(teach) == ["A"]


# ---------- Cover


@pytest.fixture
def uploads(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    """What reaches object storage, without one."""
    files: dict[str, bytes] = {}
    monkeypatch.setattr(storage, "upload", lambda key, data, mime: files.update({key: data}))
    return files


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_cover(teach: World, uploads: dict[str, bytes], fmt: str) -> None:
    from test_course_outline_api import republish  # it imports this module

    course = teaches(teach, teach.course("A"))
    teach.lessons(course, "PUBLISHED")
    path = f"/courses/{course}/cover"
    res = teach.client.put(path, content=image(fmt=fmt))
    assert res.status_code == 200, res.text
    [(key, data)] = uploads.items()
    assert key.startswith(f"covers/{course}/")
    with Image.open(io.BytesIO(data)) as saved:
        assert (saved.format, saved.size) == ("WEBP", (1280, 720))
    assert key in res.json()["coverUrl"]
    assert teach.get("/course-slugs/khoa-1")["coverUrl"] is None
    # Learners and the list see it once published; the ETag moves on: the form can keep saving.
    tag = res.headers["ETag"]
    assert patch(teach, course, etag=tag, title="Đổi").status_code == 200
    republish(teach, course)
    assert key in teach.get("/catalog/courses")["items"][0]["coverUrl"]
    assert key in teach.get("/course-slugs/khoa-1")["coverUrl"]
    assert key in teach.get("/authoring/courses")["items"][0]["coverUrl"]

    assert teach.client.put(path, content=image(fmt=fmt)).status_code == 200  # the same again
    assert teach.client.delete(path).json()["coverUrl"] is None


def test_cover_refused(teach: World, uploads: dict[str, bytes]) -> None:
    course = teaches(teach, teach.course("A"))
    for content, status, code in (
        (b"", 422, "COVER_UNREADABLE"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", 422, "COVER_UNREADABLE"),
        (image()[:200], 422, "COVER_UNREADABLE"),
        (image(fmt="GIF"), 422, "COVER_UNREADABLE"),
        (image(1279, 720), 422, "COVER_TOO_SMALL"),
        (b"x" * (5 * 1024 * 1024 + 1), 413, "COVER_TOO_LARGE"),
    ):
        res = teach.client.put(f"/courses/{course}/cover", content=content)
        assert (res.status_code, res.json()["code"]) == (status, code)
    assert uploads == {}


def test_departments_list(teach: World) -> None:
    teach.insert("core.departments", code="CU", name="Phòng cũ", is_active=False)
    names = [d["name"] for d in teach.get("/departments")]
    assert set(names) == {"CNTT", "Khối Kinh doanh", "Kinh doanh Hà Nội"}
    assert len(teach.get("/departments", includeInactive=True)) == 4
