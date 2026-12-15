"""Sample departments, categories, courses and enrollments for local development.

Called by ``cli seed-dev`` after the accounts exist. Safe to run again: a course that
is already there (by slug) is left as it is, with its enrollments.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import (
    Category,
    ContentStatus,
    Course,
    CourseDepartment,
    CourseInstructor,
    CourseLevel,
    CourseStatus,
    CourseTag,
    Lesson,
    LessonType,
    Module,
    SelfEnrollScope,
    Tag,
)
from xlearn_core.common.db.models.core import Department, User
from xlearn_core.common.db.models.learning import (
    Enrollment,
    EnrollmentStatus,
    EnrollmentType,
    LessonProgress,
    ProgressStatus,
)
from xlearn_shared.ids import uuid7

LEARNER = "learner@x.internal"
INSTRUCTOR = "instructor@x.internal"

# code, name, parent code
DEPARTMENTS: list[tuple[str, str, str | None]] = [
    ("KD", "Khối Kinh doanh", None),
    ("KD-HN", "Phòng Kinh doanh Hà Nội", "KD"),
    ("CNTT", "Phòng Công nghệ thông tin", None),
]
USER_DEPARTMENTS = {LEARNER: "KD-HN", INSTRUCTOR: "CNTT"}

# slug, name, parent slug
CATEGORIES: list[tuple[str, str, str | None]] = [
    ("ky-nang-mem", "Kỹ năng mềm", None),
    ("giao-tiep", "Giao tiếp", "ky-nang-mem"),
    ("ky-thuat", "Kỹ thuật", None),
    ("quan-ly", "Quản lý", None),
    ("an-toan", "An toàn", None),
]

BASIC, MID, HIGH = CourseLevel.BASIC, CourseLevel.INTERMEDIATE, CourseLevel.ADVANCED


@dataclass(frozen=True)
class SeedEnrollment:
    """The dev learner's enrollment: ``done`` finished lessons out of the course's."""

    assigned: bool
    done: int
    due_in_days: int | None = None


@dataclass(frozen=True)
class SeedCourse:
    slug: str
    title: str
    category: str
    level: CourseLevel
    minutes: int
    lessons: int
    summary: str
    tags: tuple[str, ...] = ()
    self_enroll: bool = True
    departments: tuple[str, ...] = ()
    enrollment: SeedEnrollment | None = None
    status: CourseStatus = CourseStatus.PUBLISHED


COURSES: list[SeedCourse] = [
    SeedCourse(
        "an-toan-ve-sinh-lao-dong-2026",
        "An toàn & vệ sinh lao động 2026",
        "an-toan",
        BASIC,
        90,
        8,
        "Quy định an toàn bắt buộc và cách xử lý sự cố tại nơi làm việc.",
        ("an-toan", "bat-buoc"),
        enrollment=SeedEnrollment(assigned=True, done=3, due_in_days=5),
    ),
    SeedCourse(
        "bao-mat-thong-tin",
        "Bảo mật thông tin cho nhân viên",
        "an-toan",
        BASIC,
        120,
        11,
        "Nhận biết lừa đảo, đặt mật khẩu tốt và bảo vệ dữ liệu công ty.",
        ("bao-mat",),
        enrollment=SeedEnrollment(assigned=True, done=7, due_in_days=30),
    ),
    SeedCourse(
        "quy-tac-ung-xu",
        "Quy tắc ứng xử & đạo đức kinh doanh",
        "quan-ly",
        BASIC,
        45,
        4,
        "Chuẩn mực ứng xử với đồng nghiệp, khách hàng và đối tác.",
        # Closed to self-enrolment: only in My courses, never in the catalog (Q-13).
        self_enroll=False,
        enrollment=SeedEnrollment(assigned=True, done=0, due_in_days=-3),
    ),
    SeedCourse(
        "excel-nang-cao",
        "Excel nâng cao cho báo cáo bán hàng",
        "ky-thuat",
        MID,
        130,
        9,
        "PivotTable, Power Query và biểu đồ cho báo cáo hằng tuần.",
        ("excel", "bao-cao"),
        enrollment=SeedEnrollment(assigned=False, done=2),
    ),
    SeedCourse(
        "quan-ly-thoi-gian",
        "Quản lý thời gian & ưu tiên công việc",
        "ky-nang-mem",
        BASIC,
        55,
        5,
        "Lập kế hoạch tuần và chọn việc quan trọng trước.",
        enrollment=SeedEnrollment(assigned=False, done=0),
    ),
    SeedCourse(
        "dam-phan-voi-khach-hang",
        "Kỹ năng đàm phán với khách hàng",
        "giao-tiep",
        MID,
        75,
        6,
        "Chuẩn bị, lắng nghe và chốt thỏa thuận hai bên cùng có lợi.",
        ("ban-hang",),
        departments=("KD",),
        enrollment=SeedEnrollment(assigned=False, done=6),
    ),
    SeedCourse(
        "giao-tiep-hybrid",
        "Giao tiếp rõ ràng trong môi trường hybrid",
        "giao-tiep",
        BASIC,
        80,
        6,
        "Viết và họp hiệu quả khi đồng nghiệp làm việc ở nhiều nơi.",
    ),
    SeedCourse(
        "kem-cap-va-phan-hoi",
        "Kèm cặp & phản hồi cho trưởng nhóm",
        "quan-ly",
        HIGH,
        45,
        6,
        "Đưa phản hồi cụ thể và đồng hành cùng từng thành viên.",
    ),
    SeedCourse(
        "sql-co-ban",
        "SQL cơ bản cho người phân tích dữ liệu",
        "ky-thuat",
        BASIC,
        150,
        10,
        "Truy vấn, lọc, gộp và nối bảng trên dữ liệu bán hàng.",
        ("sql", "du-lieu"),
    ),
    SeedCourse(
        "thuyet-trinh-thuyet-phuc",
        "Thuyết trình thuyết phục",
        "giao-tiep",
        MID,
        60,
        5,
        "Dựng câu chuyện, thiết kế slide gọn và trả lời câu hỏi khó.",
    ),
    SeedCourse(
        "van-hanh-kubernetes",
        "Vận hành Kubernetes",
        "ky-thuat",
        HIGH,
        240,
        12,
        "Triển khai, theo dõi và xử lý sự cố trên cụm nội bộ.",
        departments=("CNTT",),  # the dev learner must not see it
    ),
    SeedCourse(
        "tiep-don-khach-hang",
        "Tiếp đón khách hàng tại văn phòng",
        "giao-tiep",
        BASIC,
        30,
        3,
        "Bản nháp, chưa xuất bản.",
        status=CourseStatus.DRAFT,
    ),
    SeedCourse(
        "xu-ly-tinh-huong-kho",
        "Xử lý tình huống khó với khách hàng",
        "ky-nang-mem",
        MID,
        50,
        5,
        "Giữ bình tĩnh, ghi nhận vấn đề và đưa phương án phù hợp.",
    ),
]


async def seed_courses(db: AsyncSession) -> int:
    """Adds what is missing and commits; returns the number of courses created."""
    users = {
        u.email: u
        for u in await db.scalars(select(User).where(User.email.in_([LEARNER, INSTRUCTOR])))
    }
    learner, instructor = users[LEARNER], users[INSTRUCTOR]

    departments = {d.code: d for d in await db.scalars(select(Department))}
    for code, name, parent in DEPARTMENTS:
        if code not in departments:
            departments[code] = Department(
                id=uuid7(),
                code=code,
                name=name,
                parent_id=departments[parent].id if parent else None,
            )
            db.add(departments[code])
            await db.flush()
    for email, code in USER_DEPARTMENTS.items():
        if users[email].department_id is None:
            users[email].department_id = departments[code].id

    categories = {c.slug: c for c in await db.scalars(select(Category))}
    for order, (slug, name, parent) in enumerate(CATEGORIES):
        if slug not in categories:
            categories[slug] = Category(
                id=uuid7(),
                slug=slug,
                name=name,
                sort_order=order,
                parent_id=categories[parent].id if parent else None,
            )
            db.add(categories[slug])
            await db.flush()

    tags = {t.name: t for t in await db.scalars(select(Tag))}
    existing = set(await db.scalars(select(Course.slug)))
    now = datetime.now(UTC)
    created = 0
    for index, seed in enumerate(COURSES):
        if seed.slug in existing:
            continue
        created += 1
        published = seed.status == CourseStatus.PUBLISHED
        course = Course(
            id=uuid7(),
            slug=seed.slug,
            title=seed.title,
            short_description=seed.summary,
            category_id=categories[seed.category].id,
            level=seed.level,
            estimated_minutes=seed.minutes,
            status=seed.status,
            self_enroll_enabled=seed.self_enroll,
            self_enroll_scope=(
                SelfEnrollScope.DEPARTMENTS if seed.departments else SelfEnrollScope.COMPANY
            ),
            published_at=now - timedelta(days=index + 1) if published else None,
            published_by=instructor.id if published else None,
            created_by=instructor.id,
        )
        db.add(course)
        await db.flush()
        db.add(
            CourseInstructor(
                course_id=course.id,
                user_id=instructor.id,
                is_owner=True,
                assigned_by=instructor.id,
            )
        )
        for code in seed.departments:
            db.add(CourseDepartment(course_id=course.id, department_id=departments[code].id))
        for name in seed.tags:
            if name not in tags:
                tags[name] = Tag(id=uuid7(), name=name, created_by=instructor.id)
                db.add(tags[name])
                await db.flush()
            db.add(CourseTag(course_id=course.id, tag_id=tags[name].id))
        lesson_ids = await _add_lessons(db, course, seed)
        if seed.enrollment:
            await _enroll(db, learner, instructor, course, lesson_ids, seed.enrollment, now, index)
    await db.commit()
    return created


async def _add_lessons(db: AsyncSession, course: Course, seed: SeedCourse) -> list[uuid.UUID]:
    status = (
        ContentStatus.PUBLISHED if seed.status == CourseStatus.PUBLISHED else ContentStatus.DRAFT
    )
    module = Module(
        id=uuid7(), course_id=course.id, title="Nội dung khóa học", position=1, status=status
    )
    db.add(module)
    await db.flush()
    types = (LessonType.VIDEO, LessonType.TEXT, LessonType.SLIDES, LessonType.QUIZ)
    lessons = [
        Lesson(
            id=uuid7(),
            module_id=module.id,
            course_id=course.id,
            title=f"Bài {n + 1}",
            type=types[n % len(types)],
            position=n + 1,
            status=status,
            estimated_minutes=max(1, seed.minutes // seed.lessons),
        )
        for n in range(seed.lessons)
    ]
    db.add_all(lessons)
    await db.flush()
    return [lesson.id for lesson in lessons]


async def _enroll(
    db: AsyncSession,
    learner: User,
    instructor: User,
    course: Course,
    lesson_ids: list[uuid.UUID],
    seed: SeedEnrollment,
    now: datetime,
    index: int,
) -> None:
    finished = seed.done == len(lesson_ids)
    enrollment = Enrollment(
        id=uuid7(),
        user_id=learner.id,
        course_id=course.id,
        type=EnrollmentType.ASSIGNED if seed.assigned else EnrollmentType.SELF,
        status=EnrollmentStatus.COMPLETED if finished else EnrollmentStatus.ACTIVE,
        due_date=(
            (now + timedelta(days=seed.due_in_days)).date()
            if seed.due_in_days is not None
            else None
        ),
        progress_pct=Decimal(100 * seed.done) / len(lesson_ids),
        last_lesson_id=lesson_ids[seed.done - 1] if seed.done else None,
        enrolled_by=instructor.id if seed.assigned else None,
        enrolled_at=now - timedelta(days=20),
        last_accessed_at=now - timedelta(days=index + 1) if seed.done else None,
        completed_at=now - timedelta(days=2) if finished else None,
    )
    db.add(enrollment)
    await db.flush()
    for lesson_id in lesson_ids[: seed.done]:
        db.add(
            LessonProgress(
                user_id=learner.id,
                lesson_id=lesson_id,
                enrollment_id=enrollment.id,
                status=ProgressStatus.COMPLETED,
                completed_at=now - timedelta(days=2),
            )
        )
