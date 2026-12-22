"""Sample departments, categories, courses and enrollments for local development.

Called by ``cli seed-dev`` after the accounts exist. Safe to run again: a course that
is already there (by slug) is left as it is, with its enrollments; only text lessons
that have no body yet are given one, slide lessons without a deck a deck, and video
lessons without a video the sample video; images and the video go to object storage.
"""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import certificates, storage
from xlearn_core.common.db.models.bank import (
    Question,
    QuestionSource,
    QuestionStatus,
    QuestionTopic,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import (
    Category,
    CompletionRule,
    ContentStatus,
    Course,
    CourseDepartment,
    CourseInstructor,
    CourseLevel,
    CourseStatus,
    CourseTag,
    Lesson,
    LessonRevision,
    LessonType,
    MediaAsset,
    MediaKind,
    MediaStatus,
    Module,
    Quiz,
    QuizSlot,
    QuizSlotKind,
    Resource,
    ResourceKind,
    SelfEnrollScope,
    Slide,
    SlideDeck,
    SlideDeckStatus,
    Tag,
    Topic,
    VideoCheckpoint,
)
from xlearn_core.common.db.models.core import Department, User
from xlearn_core.common.db.models.learning import (
    Enrollment,
    EnrollmentStatus,
    EnrollmentType,
    LessonProgress,
    ProgressStatus,
)
from xlearn_core.dev_lesson_texts import DEFAULT_TEXT, TEXTS, Node, document
from xlearn_core.dev_quizzes import QUIZZES, SeedQuestion
from xlearn_core.dev_quizzes import SAMPLE as SAMPLE_QUIZ
from xlearn_core.dev_slides import DECKS, IMAGES, SAMPLE, SeedDeck
from xlearn_core.dev_videos import (
    ABOUT,
    CHECKPOINTS,
    DEFAULT_ABOUT,
    DEFAULT_CHECKPOINTS,
    SEEKABLE,
    VIDEO_DURATION_MS,
    VIDEO_FILE,
)
from xlearn_core.modules.lessons.rich_text import plain_text
from xlearn_shared.ids import uuid7

LEARNER = "learner@x.internal"
INSTRUCTOR = "instructor@x.internal"  # a training manager, owns every sample course
INVITED = "instructor2@x.internal"  # an instructor invited to the first INVITED_TO courses
INVITED_TO = 2

# code, name, parent code
DEPARTMENTS: list[tuple[str, str, str | None]] = [
    ("KD", "Khối Kinh doanh", None),
    ("KD-HN", "Phòng Kinh doanh Hà Nội", "KD"),
    ("KD-HCM", "Phòng Kinh doanh TP. Hồ Chí Minh", "KD"),
    ("CNTT", "Phòng Công nghệ thông tin", None),
]
# email, department code, employee code
EMPLOYEES: list[tuple[str, str, str]] = [
    (LEARNER, "KD-HN", "NV0001"),
    (INSTRUCTOR, "CNTT", "NV0002"),
    ("instructor2@x.internal", "KD", "NV0003"),
    ("an.le@x.internal", "KD-HN", "NV0004"),
    ("binh.vu@x.internal", "KD-HN", "NV0005"),
    ("chi.do@x.internal", "KD-HN", "NV0006"),
    ("dung.bui@x.internal", "KD-HCM", "NV0007"),
    ("ha.dang@x.internal", "KD-HCM", "NV0008"),
    ("khoa.ngo@x.internal", "CNTT", "NV0009"),
    ("linh.pham@x.internal", "CNTT", "NV0010"),
    ("nam.tran@x.internal", "KD", "NV0011"),
]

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
    """The dev learner's enrollment: the first ``done`` lessons are finished."""

    assigned: bool
    done: int
    due_in_days: int | None = None
    opened_next: bool = False  # the lesson after them is in progress
    removed: bool = False
    completed_days_ago: int = 2  # when every lesson is done


@dataclass(frozen=True)
class SeedLesson:
    title: str
    type: LessonType
    minutes: int
    required: bool = True
    after_previous: bool = False  # locked until the lesson before it is finished


@dataclass(frozen=True)
class SeedModule:
    title: str
    lessons: tuple[SeedLesson, ...]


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
    description: str | None = None
    completion_rule: CompletionRule = CompletionRule.ALL_LESSONS
    certificate: bool = False
    certificate_months: int | None = None
    modules: tuple[SeedModule, ...] = ()  # empty: ``lessons`` generated ones in a hidden module


VIDEO, TEXT, SLIDES, QUIZ = LessonType.VIDEO, LessonType.TEXT, LessonType.SLIDES, LessonType.QUIZ

SECURITY_MODULES = (
    SeedModule(
        "Nhận thức về an toàn thông tin",
        (
            SeedLesson("Vì sao dữ liệu công ty cần được bảo vệ", VIDEO, 8),
            SeedLesson("Phân loại thông tin nội bộ", TEXT, 7),
            SeedLesson("Trách nhiệm của mỗi nhân viên", SLIDES, 10),
        ),
    ),
    SeedModule(
        "Lừa đảo qua email & mạng xã hội",
        (
            SeedLesson("Phishing là gì và vì sao nguy hiểm", VIDEO, 6),
            SeedLesson("Mạo danh qua tin nhắn & mạng xã hội", VIDEO, 7),
            SeedLesson("Kiểm tra liên kết và tệp đính kèm", TEXT, 5),
            SeedLesson("Nhận diện email lừa đảo", VIDEO, 8),
            SeedLesson("Kiểm tra cuối chương 2", QUIZ, 10, after_previous=True),
        ),
    ),
    SeedModule(
        "Mật khẩu, thiết bị & báo cáo sự cố",
        (
            SeedLesson("Đặt mật khẩu mạnh và dùng trình quản lý mật khẩu", VIDEO, 12),
            SeedLesson("Dùng thiết bị cá nhân an toàn", TEXT, 13, required=False),
            SeedLesson("Quy trình báo cáo sự cố", SLIDES, 10),
        ),
    ),
)
HYBRID_MODULES = (
    SeedModule(
        "Viết rõ ràng",
        (
            SeedLesson("Nguyên tắc viết ngắn gọn", VIDEO, 12),
            SeedLesson("Email và tin nhắn công việc", TEXT, 10),
            SeedLesson("Kiểm tra nhanh chương 1", QUIZ, 8, after_previous=True),
        ),
    ),
    SeedModule(
        "Họp hiệu quả từ xa",
        (
            SeedLesson("Chuẩn bị chương trình họp", VIDEO, 15),
            SeedLesson("Ghi biên bản và theo dõi việc sau họp", SLIDES, 20),
            SeedLesson("Mẫu biên bản họp tham khảo", TEXT, 15, required=False),
        ),
    ),
)


REMOTE_MODULES = (
    SeedModule(
        "Làm việc từ xa hiệu quả",
        (
            SeedLesson("Vì sao làm việc từ xa cần quy ước chung", TEXT, 4),
            SeedLesson("Một quy tắc để nhớ", TEXT, 1),
            SeedLesson("Tự rà soát trước khi bắt đầu", TEXT, 2, after_previous=True),
        ),
    ),
)


# Short names, like Moodle's (courses.code). Set on the sample courses every run, so a database
# migrated before codes existed (K0001…) gets them too.
CODES: dict[str, str] = {
    "an-toan-ve-sinh-lao-dong-2026": "ATVSLD-2026",
    "bao-mat-thong-tin": "BMTT-101",
    "quy-tac-ung-xu": "QTUX-101",
    "excel-nang-cao": "EXCEL-201",
    "quan-ly-thoi-gian": "QLTG-101",
    "dam-phan-voi-khach-hang": "DPKH-201",
    "giao-tiep-hybrid": "GTHB-101",
    "an-toan-ve-sinh-lao-dong-2025": "ATVSLD-2025",
    "phong-chay-chua-chay-2025": "PCCC-2025",
    "lam-viec-tu-xa": "LVTX-101",
    "kem-cap-va-phan-hoi": "KCPH-201",
    "sql-co-ban": "SQL-101",
    "thuyet-trinh-thuyet-phuc": "TTTP-201",
    "van-hanh-kubernetes": "K8S-301",
    "tiep-don-khach-hang": "TDKH-101",
    "xu-ly-tinh-huong-kho": "XLTH-201",
}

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
        enrollment=SeedEnrollment(assigned=True, done=6, due_in_days=30, opened_next=True),
        description=(
            "Nhận diện các rủi ro an toàn thông tin thường gặp ở văn phòng: email lừa đảo, "
            "mật khẩu yếu, thiết bị cá nhân.\n\n"
            "Sau khóa học, bạn biết cách xử lý và báo cáo sự cố đúng quy trình của công ty."
        ),
        completion_rule=CompletionRule.ALL_LESSONS_AND_EXAM,
        certificate=True,
        certificate_months=12,
        modules=SECURITY_MODULES,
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
        certificate=True,  # never expires
    ),
    SeedCourse(
        "giao-tiep-hybrid",
        "Giao tiếp rõ ràng trong môi trường hybrid",
        "giao-tiep",
        BASIC,
        80,
        6,
        "Viết và họp hiệu quả khi đồng nghiệp làm việc ở nhiều nơi.",
        description="Dành cho nhóm có thành viên làm việc tại văn phòng và từ xa.",
        certificate=True,
        modules=HYBRID_MODULES,
    ),
    SeedCourse(
        # Text lessons only: the one sample course that can be finished so far.
        "lam-viec-tu-xa",
        "Làm việc từ xa hiệu quả",
        "ky-nang-mem",
        BASIC,
        7,
        3,
        "Quy ước chung để nhóm phối hợp tốt khi không ngồi cùng phòng.",
        modules=REMOTE_MODULES,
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
        enrollment=SeedEnrollment(assigned=False, done=1, removed=True),
    ),
    # Last year's mandatory courses, finished long ago: their certificates have expired or
    # are about to (UC-13).
    SeedCourse(
        "an-toan-ve-sinh-lao-dong-2025",
        "An toàn & vệ sinh lao động 2025",
        "an-toan",
        BASIC,
        90,
        4,
        "Bản năm 2025 của khóa an toàn bắt buộc.",
        status=CourseStatus.ARCHIVED,
        enrollment=SeedEnrollment(assigned=True, done=4, completed_days_ago=400),
        certificate=True,
        certificate_months=12,
    ),
    SeedCourse(
        "phong-chay-chua-chay-2025",
        "Phòng cháy chữa cháy cơ sở 2025",
        "an-toan",
        BASIC,
        60,
        3,
        "Sử dụng bình chữa cháy và thoát hiểm an toàn.",
        status=CourseStatus.ARCHIVED,
        enrollment=SeedEnrollment(assigned=True, done=3, completed_days_ago=350),
        certificate=True,
        certificate_months=12,
    ),
]


async def seed_courses(db: AsyncSession) -> int:
    """Adds what is missing and commits; returns the number of courses created."""
    users = {
        u.email: u
        for u in await db.scalars(select(User).where(User.email.in_([e[0] for e in EMPLOYEES])))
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
    for email, code, employee_code in EMPLOYEES:
        user = users[email]
        user.department_id = user.department_id or departments[code].id
        user.employee_code = user.employee_code or employee_code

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
    by_slug = {seed.slug: seed for seed in COURSES}
    for course in await db.scalars(select(Course).where(Course.slug.in_(CODES))):
        course.code = CODES[course.slug]
        # As the instructor would set them (UC-15 step 4), for databases seeded before UC-13.
        course.issues_certificate = by_slug[course.slug].certificate
        course.certificate_validity_months = by_slug[course.slug].certificate_months
    await db.flush()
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
            code=CODES[seed.slug],
            title=seed.title,
            short_description=seed.summary,
            description=seed.description,
            completion_rule=seed.completion_rule,
            issues_certificate=seed.certificate,
            certificate_validity_months=seed.certificate_months,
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
        if index < INVITED_TO and INVITED in users:
            db.add(
                CourseInstructor(
                    course_id=course.id,
                    user_id=users[INVITED].id,
                    is_owner=False,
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
        lessons = await _add_lessons(db, course, seed)
        if seed.enrollment:
            await _enroll(db, learner, instructor, course, lessons, seed.enrollment, now, index)
    await _add_lesson_texts(db, instructor, now)
    await _add_slide_decks(db, instructor, now)
    await _add_videos(db, instructor, now)
    await _add_checkpoints(db, instructor)
    await _add_quizzes(db, instructor, now)
    await _add_certificates(db, learner)
    await db.commit()
    return created


async def _add_certificates(db: AsyncSession, learner: User) -> None:
    """The certificates the dev learner would have got for the courses already finished,
    dated when they were finished (UC-13)."""
    finished = await db.execute(
        select(Enrollment, Course)
        .join(Course, Course.id == Enrollment.course_id)
        .where(
            Enrollment.user_id == learner.id,
            Enrollment.status == EnrollmentStatus.COMPLETED,
            Course.issues_certificate,
        )
    )
    for enrollment, course in finished:
        assert enrollment.completed_at is not None
        await certificates.issue_for_course(db, learner.id, course, enrollment.completed_at)


def _generated_lessons(seed: SeedCourse) -> tuple[SeedLesson, ...]:
    kinds = (
        ("Giới thiệu chủ đề", VIDEO),
        ("Khái niệm chính", TEXT),
        ("Ví dụ minh họa", SLIDES),
        ("Kiểm tra nhanh", QUIZ),
    )
    return tuple(
        SeedLesson(
            f"{kinds[n % 4][0]} (phần {n // 4 + 1})",
            kinds[n % 4][1],
            max(1, seed.minutes // seed.lessons),
        )
        for n in range(seed.lessons)
    )


async def _add_lessons(db: AsyncSession, course: Course, seed: SeedCourse) -> list[Lesson]:
    status = (
        ContentStatus.PUBLISHED if seed.status == CourseStatus.PUBLISHED else ContentStatus.DRAFT
    )
    modules = seed.modules or (SeedModule("Nội dung khóa học", _generated_lessons(seed)),)
    lessons: list[Lesson] = []
    for m, seed_module in enumerate(modules):
        module = Module(
            id=uuid7(),
            course_id=course.id,
            title=seed_module.title,
            position=m + 1,
            is_default=not seed.modules,
            status=status,
        )
        db.add(module)
        await db.flush()
        for n, seed_lesson in enumerate(seed_module.lessons):
            lesson = Lesson(
                id=uuid7(),
                module_id=module.id,
                course_id=course.id,
                title=seed_lesson.title,
                type=seed_lesson.type,
                position=n + 1,
                status=status,
                is_required=seed_lesson.required,
                estimated_minutes=seed_lesson.minutes,
                prerequisite_lesson_id=lessons[-1].id if seed_lesson.after_previous else None,
            )
            db.add(lesson)
            await db.flush()
            lessons.append(lesson)
    return lessons


async def _enroll(
    db: AsyncSession,
    learner: User,
    instructor: User,
    course: Course,
    lessons: list[Lesson],
    seed: SeedEnrollment,
    now: datetime,
    index: int,
) -> None:
    finished = seed.done == len(lessons)
    required = [lesson for lesson in lessons if lesson.is_required]
    done_required = sum(lesson.is_required for lesson in lessons[: seed.done])
    opened = seed.done + (1 if seed.opened_next else 0)
    if seed.removed:
        status = EnrollmentStatus.REMOVED
    else:
        status = EnrollmentStatus.COMPLETED if finished else EnrollmentStatus.ACTIVE
    enrollment = Enrollment(
        id=uuid7(),
        user_id=learner.id,
        course_id=course.id,
        type=EnrollmentType.ASSIGNED if seed.assigned else EnrollmentType.SELF,
        status=status,
        due_date=(
            (now + timedelta(days=seed.due_in_days)).date()
            if seed.due_in_days is not None
            else None
        ),
        progress_pct=Decimal(100 * done_required) / len(required),
        last_lesson_id=lessons[opened - 1].id if opened else None,
        enrolled_by=instructor.id if seed.assigned else None,
        enrolled_at=now - timedelta(days=max(20, seed.completed_days_ago + 10)),
        last_accessed_at=(
            now - timedelta(days=max(index + 1, seed.completed_days_ago if finished else 0))
            if seed.done
            else None
        ),
        completed_at=now - timedelta(days=seed.completed_days_ago) if finished else None,
        removed_at=now - timedelta(days=1) if seed.removed else None,
        removed_by=instructor.id if seed.removed else None,
        removed_reason="Đăng ký nhầm khóa" if seed.removed else None,
    )
    db.add(enrollment)
    await db.flush()
    for index_, lesson in enumerate(lessons[:opened]):
        done = index_ < seed.done
        db.add(
            LessonProgress(
                user_id=learner.id,
                lesson_id=lesson.id,
                enrollment_id=enrollment.id,
                status=ProgressStatus.COMPLETED if done else ProgressStatus.IN_PROGRESS,
                completed_at=now - timedelta(days=seed.completed_days_ago) if done else None,
            )
        )


async def _add_lesson_texts(db: AsyncSession, instructor: User, now: datetime) -> None:
    """Only in the sample courses: another lesson without a body may be somebody's draft."""
    lessons = await db.scalars(
        select(Lesson)
        .join(Course, Course.id == Lesson.course_id)
        .where(
            Course.slug.in_([seed.slug for seed in COURSES]),
            Lesson.type == LessonType.TEXT,
            Lesson.status == ContentStatus.PUBLISHED,
            Lesson.published_revision_id.is_(None),
            Lesson.draft_revision_id.is_(None),
        )
    )
    for lesson in lessons.all():
        await _publish_body(db, lesson, TEXTS.get(lesson.title, DEFAULT_TEXT), instructor, now)


async def _publish_body(
    db: AsyncSession, lesson: Lesson, blocks: tuple[Node, ...], instructor: User, now: datetime
) -> None:
    body = document(blocks)
    revision = LessonRevision(
        id=uuid7(),
        lesson_id=lesson.id,
        revision_no=1,
        body=body,
        body_text=plain_text(body),
        created_by=instructor.id,
        published_at=now,
    )
    db.add(revision)
    await db.flush()
    lesson.published_revision_id = lesson.draft_revision_id = revision.id


async def _add_slide_decks(db: AsyncSession, instructor: User, now: datetime) -> None:
    """Like the texts, only in the sample courses and only where there is no deck yet."""
    lessons = await db.scalars(
        select(Lesson)
        .join(Course, Course.id == Lesson.course_id)
        .where(
            Course.slug.in_([seed.slug for seed in COURSES]),
            Lesson.type == LessonType.SLIDES,
            Lesson.status == ContentStatus.PUBLISHED,
            ~select(SlideDeck.id).where(SlideDeck.lesson_id == Lesson.id).exists(),
        )
    )
    images: dict[str, list[MediaAsset]] = {}
    for lesson in lessons.all():
        seed = DECKS.get(lesson.title, SAMPLE)
        if seed.name not in images:
            images[seed.name] = await _slide_images(db, seed, instructor)
        deck = SlideDeck(
            id=uuid7(),
            lesson_id=lesson.id,
            version=1,
            status=SlideDeckStatus.ACCEPTED,
            created_by=instructor.id,
            accepted_by=instructor.id,
            accepted_at=now,
        )
        db.add(deck)
        await db.flush()
        for n, (slide, image) in enumerate(zip(seed.slides, images[seed.name], strict=True), 1):
            db.add(
                Slide(
                    id=uuid7(),
                    deck_id=deck.id,
                    position=n,
                    title=slide.title,
                    text_content=f"{slide.title}\n{slide.text}",
                    speaker_notes=slide.notes,
                    image_media_asset_id=image.id,
                )
            )
        if lesson.published_revision_id is None and lesson.draft_revision_id is None:
            await _publish_body(db, lesson, seed.about, instructor, now)


async def _slide_images(db: AsyncSession, seed: SeedDeck, instructor: User) -> list[MediaAsset]:
    """Uploads the page images; lessons with the same deck share them. The hash in the key
    gives a changed image a new address."""
    await asyncio.to_thread(storage.ensure_bucket)
    assets = []
    for n in range(1, len(seed.slides) + 1):
        data = await asyncio.to_thread((IMAGES / seed.name / f"{n}.webp").read_bytes)
        digest = hashlib.sha256(data).hexdigest()
        key = f"slides/dev/{seed.name}/{n}-{digest[:12]}.webp"
        await asyncio.to_thread(storage.upload, key, data, "image/webp")
        asset = await db.scalar(select(MediaAsset).where(MediaAsset.storage_key == key))
        if asset is None:
            asset = MediaAsset(
                id=uuid7(),
                kind=MediaKind.IMAGE,
                storage_key=key,
                mime_type="image/webp",
                size_bytes=len(data),
                checksum_sha256=digest,
                status=MediaStatus.READY,
                uploaded_by=instructor.id,
            )
            db.add(asset)
            await db.flush()
        assets.append(asset)
    return assets


async def _add_videos(db: AsyncSession, instructor: User, now: datetime) -> None:
    """Like the texts, only in the sample courses and only where there is no video yet.
    Every lesson plays the same file."""
    lessons = (
        await db.scalars(
            select(Lesson)
            .join(Course, Course.id == Lesson.course_id)
            .where(
                Course.slug.in_([seed.slug for seed in COURSES]),
                Lesson.type == LessonType.VIDEO,
                Lesson.status == ContentStatus.PUBLISHED,
                ~select(Resource.id)
                .where(Resource.lesson_id == Lesson.id, Resource.kind == ResourceKind.MAIN_VIDEO)
                .exists(),
            )
        )
    ).all()
    if not lessons:
        return
    video = await _sample_video(db, instructor)
    for lesson in lessons:
        db.add(
            Resource(
                id=uuid7(),
                lesson_id=lesson.id,
                kind=ResourceKind.MAIN_VIDEO,
                media_asset_id=video.id,
            )
        )
        lesson.allow_seek_forward = lesson.title in SEEKABLE
        if lesson.published_revision_id is None and lesson.draft_revision_id is None:
            await _publish_body(db, lesson, ABOUT.get(lesson.title, DEFAULT_ABOUT), instructor, now)


async def _add_checkpoints(db: AsyncSession, instructor: User) -> None:
    """In-video questions (UC-05), only in video lessons of the sample courses without any."""
    lessons = await db.scalars(
        select(Lesson)
        .join(Course, Course.id == Lesson.course_id)
        .where(
            Course.slug.in_([seed.slug for seed in COURSES]),
            Lesson.type == LessonType.VIDEO,
            Lesson.status == ContentStatus.PUBLISHED,
            ~select(VideoCheckpoint.id).where(VideoCheckpoint.lesson_id == Lesson.id).exists(),
        )
    )
    for lesson in lessons.all():
        for seed in CHECKPOINTS.get(lesson.title, DEFAULT_CHECKPOINTS):
            qid = await _add_question(db, lesson.course_id, seed.question, instructor, None)
            db.add(
                VideoCheckpoint(
                    id=uuid7(),
                    lesson_id=lesson.id,
                    at_ms=seed.at_ms,
                    question_id=qid,
                    allow_skip=seed.allow_skip,
                    show_explanation=seed.show_explanation,
                    created_by=instructor.id,
                )
            )
        await db.flush()


async def _sample_video(db: AsyncSession, instructor: User) -> MediaAsset:
    await asyncio.to_thread(storage.ensure_bucket)
    data = await asyncio.to_thread(VIDEO_FILE.read_bytes)
    digest = hashlib.sha256(data).hexdigest()
    key = f"videos/dev/mau-{digest[:12]}.mp4"
    await asyncio.to_thread(storage.upload, key, data, "video/mp4")
    asset = await db.scalar(select(MediaAsset).where(MediaAsset.storage_key == key))
    if asset is None:
        asset = MediaAsset(
            id=uuid7(),
            kind=MediaKind.VIDEO,
            storage_key=key,
            original_filename="mau.mp4",
            mime_type="video/mp4",
            size_bytes=len(data),
            duration_ms=VIDEO_DURATION_MS,
            checksum_sha256=digest,
            status=MediaStatus.READY,
            uploaded_by=instructor.id,
        )
        db.add(asset)
        await db.flush()
    return asset


async def _add_quizzes(db: AsyncSession, instructor: User, now: datetime) -> None:
    """Like the texts, only in the sample courses and only where there is no quiz yet."""
    lessons = await db.scalars(
        select(Lesson)
        .join(Course, Course.id == Lesson.course_id)
        .where(
            Course.slug.in_([seed.slug for seed in COURSES]),
            Lesson.type == LessonType.QUIZ,
            Lesson.status == ContentStatus.PUBLISHED,
            ~select(Quiz.lesson_id).where(Quiz.lesson_id == Lesson.id).exists(),
        )
    )
    for lesson in lessons.all():
        seed = QUIZZES.get(lesson.title, SAMPLE_QUIZ)
        db.add(
            Quiz(
                lesson_id=lesson.id,
                time_limit_minutes=seed.time_limit_minutes,
                max_attempts=seed.max_attempts,
                grading_method=seed.grading_method,
                pass_score=Decimal(str(seed.pass_score)),
                shuffle_questions=seed.shuffle_questions,
                review_policy=seed.review_policy,
                review_show_explanation=seed.review_show_explanation,
                updated_by=instructor.id,
            )
        )
        await db.flush()
        position = 0
        for question in seed.fixed:
            position += 1
            qid = await _add_question(db, lesson.course_id, question, instructor, None)
            db.add(
                QuizSlot(
                    id=uuid7(),
                    lesson_id=lesson.id,
                    position=position,
                    kind=QuizSlotKind.QUESTION,
                    question_id=qid,
                    points=Decimal(str(question.points)),
                )
            )
        if seed.topic:
            topic = await _topic(db, lesson.course_id, seed.topic, instructor)
            for question in seed.pool:
                await _add_question(db, lesson.course_id, question, instructor, topic.id)
            for _ in range(seed.random_slots):
                position += 1
                db.add(
                    QuizSlot(
                        id=uuid7(),
                        lesson_id=lesson.id,
                        position=position,
                        kind=QuizSlotKind.RANDOM,
                        topic_id=topic.id,
                    )
                )
        if lesson.published_revision_id is None and lesson.draft_revision_id is None:
            await _publish_body(db, lesson, seed.about, instructor, now)
        await db.flush()


async def _topic(db: AsyncSession, course_id: uuid.UUID, name: str, instructor: User) -> Topic:
    topic = await db.scalar(select(Topic).where(Topic.course_id == course_id, Topic.name == name))
    if topic is None:
        topic = Topic(id=uuid7(), course_id=course_id, name=name, created_by=instructor.id)
        db.add(topic)
        await db.flush()
    return topic


async def _add_question(
    db: AsyncSession,
    course_id: uuid.UUID,
    seed: SeedQuestion,
    instructor: User,
    topic_id: uuid.UUID | None,
) -> uuid.UUID:
    """An APPROVED practice question with one version."""
    question = Question(
        id=uuid7(),
        course_id=course_id,
        type=seed.type,
        usage=QuestionUsage.PRACTICE,
        status=QuestionStatus.APPROVED,
        source=QuestionSource.MANUAL,
        created_by=instructor.id,
    )
    db.add(question)
    await db.flush()
    version = QuestionVersion(
        id=uuid7(),
        question_id=question.id,
        version_no=1,
        stem=seed.stem,
        options=[
            {"id": f"o{i}", "text": text, "is_correct": right}
            for i, (text, right) in enumerate(seed.options, 1)
        ]
        or None,
        accepted_answers=list(seed.accepted) or None,
        explanation=seed.explanation,
        created_by=instructor.id,
    )
    db.add(version)
    await db.flush()
    question.current_version_id = version.id
    if topic_id:
        db.add(QuestionTopic(question_id=question.id, topic_id=topic_id))
    return question.id
