"""Sample exams for local development (UC-09 to UC-12), one per case the exam list, the exam
detail, the exam attempt and its result show.

Called by ``cli seed-dev`` after the sample courses exist. Safe to run again: an exam that is
already there (by title) is left as it is. Times are relative to the first run, so an exam
seeded as upcoming becomes ongoing, then ended, as days pass.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import certificates
from xlearn_core.common.db.models.bank import (
    Question,
    QuestionSource,
    QuestionStatus,
    QuestionTopic,
    QuestionType,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import Course, Topic
from xlearn_core.common.db.models.core import Department, User
from xlearn_core.common.db.models.exam import (
    Exam,
    ExamAnswer,
    ExamAssignee,
    ExamAttempt,
    ExamAttemptQuestion,
    ExamAttemptStatus,
    ExamGradingMethod,
    ExamOverride,
    ExamQuestion,
    ExamRule,
    ExamStatus,
    ReviewMode,
)
from xlearn_core.dev_quizzes import SeedQuestion, tf
from xlearn_core.dev_seed import INSTRUCTOR, LEARNER
from xlearn_shared.ids import uuid7

SINGLE = QuestionType.SINGLE

# Config Key of the sample SEB exams. A real one comes with the .seb file (UC-20); without SEB
# the detail page shows "Không được phép truy cập" (UC-10 3b).
DEV_SEB_CONFIG_KEY = hashlib.sha256(b"xlearn-dev-seb-config").hexdigest()

# Exam questions of each course bank (usage EXAM): fixed ones, then a pool for random rules.
SECURITY = (
    tf("Mật khẩu nên dùng lại cho nhiều hệ thống để dễ nhớ.", False, "Mỗi hệ thống một mật khẩu."),
    tf("Email yêu cầu đổi mật khẩu gấp là dấu hiệu lừa đảo thường gặp.", True, "Đúng."),
    SeedQuestion(
        SINGLE,
        "Phát hiện máy tính bị nhiễm mã độc, việc đầu tiên cần làm là gì?",
        (
            ("Tắt máy và về nhà", False),
            ("Ngắt mạng và báo bộ phận CNTT", True),
            ("Tự cài phần mềm diệt virus tải trên mạng", False),
        ),
        explanation="Quy trình báo cáo sự cố.",
    ),
)
PHISHING_POOL = (
    tf("Liên kết rút gọn trong email lạ nên được mở để kiểm tra.", False, "Không mở."),
    tf("Tên miền người gửi giống tên công ty có thể là giả mạo.", True, "Đúng."),
    tf("Tin nhắn mạo danh lãnh đạo thường hối thúc chuyển tiền gấp.", True, "Đúng."),
    tf("Tệp .exe đính kèm trong email hóa đơn là an toàn.", False, "Không an toàn."),
)
# Every kind of question an exam can hold, SHORT_TEXT included (UC-11 6a).
ALL_KINDS = (
    SeedQuestion(
        SINGLE,
        "Nhận được email lạ yêu cầu cập nhật tài khoản lương qua đường link, cách xử lý đúng nhất?",
        (
            ("Bấm vào link vì email có logo công ty", False),
            ("Trả lời email để hỏi lại người gửi", False),
            ("Không bấm link, báo cho bộ phận CNTT qua kênh chính thức", True),
            ("Chuyển tiếp cho đồng nghiệp cùng kiểm tra", False),
        ),
        explanation="Quy trình báo cáo email lừa đảo.",
    ),
    SeedQuestion(
        QuestionType.MULTI,
        "Những dấu hiệu nào cho thấy một email có thể là lừa đảo?",
        (
            ("Tên miền người gửi gần giống tên miền công ty", True),
            ("Hối thúc làm ngay kẻo bị khóa tài khoản", True),
            ("Gửi từ địa chỉ nội bộ đã biết, đúng chữ ký", False),
            ("Đính kèm tệp nén có mật khẩu", True),
        ),
        explanation="Ba dấu hiệu thường gặp.",
    ),
    tf("Có thể dùng chung một mật khẩu cho email công ty và tài khoản cá nhân.", False, "Không."),
    SeedQuestion(
        QuestionType.FILL,
        "Mã xác thực gửi qua tin nhắn là một yếu tố của xác thực ___ lớp.",
        accepted=("hai", "2"),
        explanation="Xác thực hai lớp (2FA).",
    ),
    SeedQuestion(
        QuestionType.SHORT_TEXT,
        "Mô tả ngắn các bước bạn làm khi nghi máy tính bị nhiễm mã độc.",
        accepted=("Ngắt mạng và báo bộ phận CNTT",),
        explanation="Ngắt mạng, không tự xử lý, báo CNTT.",
    ),
    tf("Khóa màn hình khi rời khỏi chỗ ngồi là quy định bắt buộc.", True, "Đúng."),
)
GENERIC = (
    tf("Kỳ thi không có trợ lý AI.", True, "NFR-AI-08."),
    tf("Hết giờ thì bài làm được tự nộp.", True, "UC-11 4a."),
    tf("Có thể làm bài thi ngoài thời gian mở.", False, "Chỉ trong thời gian mở."),
)


@dataclass(frozen=True)
class SeedAttempt:
    status: ExamAttemptStatus
    days_ago: int
    right: int = 0  # submitted: the first ``right`` questions answered right, the rest wrong


@dataclass(frozen=True)
class SeedExam:
    title: str
    course: str | None  # slug; None: an exam of its own
    bank: str  # slug of the course whose bank holds its questions
    # Days from now; None: not set (opened / closed by hand).
    open_in_days: float | None
    close_in_days: float | None
    duration_minutes: int
    max_attempts: int = 1
    questions: tuple[SeedQuestion, ...] = GENERIC
    random_from: tuple[str, tuple[SeedQuestion, ...], int] | None = None  # topic, pool, count
    # Who is a candidate: the dev learner, a department code, or a course slug.
    to_learner: bool = False
    to_department: str | None = None
    to_course: str | None = None
    final_exam: bool = False  # of its course
    require_seb: bool = False
    status: ExamStatus = ExamStatus.PUBLISHED
    attempts: tuple[SeedAttempt, ...] = ()
    extra_attempts: int = 0
    results_published: bool = False
    review_mode: ReviewMode = ReviewMode.NEVER  # the default: score only (UC-12 3a)
    certificate: bool = False
    certificate_months: int | None = None


EXAMS: list[SeedExam] = [
    SeedExam(
        "Kiểm tra cuối khóa: Bảo mật thông tin",
        "bao-mat-thong-tin",
        "bao-mat-thong-tin",
        open_in_days=-2,
        close_in_days=5,
        duration_minutes=45,
        max_attempts=2,
        questions=SECURITY,
        random_from=("Nhận diện lừa đảo (thi)", PHISHING_POOL, 2),
        to_course="bao-mat-thong-tin",
        final_exam=True,
        require_seb=True,
    ),
    SeedExam(
        "Sát hạch An toàn & vệ sinh lao động 2026",
        "an-toan-ve-sinh-lao-dong-2026",
        "an-toan-ve-sinh-lao-dong-2026",
        open_in_days=5,
        close_in_days=5 + 45 / (24 * 60),
        duration_minutes=45,
        to_department="KD",  # the dev learner is in KD-HN, below it
    ),
    SeedExam(
        "Kiểm tra giữa khóa: Excel nâng cao",
        "excel-nang-cao",
        "excel-nang-cao",
        open_in_days=None,  # not scheduled yet
        close_in_days=None,
        duration_minutes=30,
        max_attempts=3,
        to_learner=True,
    ),
    SeedExam(
        "Đánh giá định kỳ: Quy tắc ứng xử",
        "quy-tac-ung-xu",
        "quy-tac-ung-xu",
        open_in_days=-1,
        close_in_days=None,  # open until closed by hand
        duration_minutes=30,
        max_attempts=2,
        to_department="KD-HN",
        attempts=(SeedAttempt(ExamAttemptStatus.IN_PROGRESS, 0),),
    ),
    SeedExam(
        "Kiểm tra cuối khóa: Quản lý thời gian",
        "quan-ly-thoi-gian",
        "quan-ly-thoi-gian",
        open_in_days=-20,
        close_in_days=-10,
        duration_minutes=20,
        max_attempts=2,
        to_course="quan-ly-thoi-gian",
        final_exam=True,
        attempts=(SeedAttempt(ExamAttemptStatus.GRADED, 15, right=3),),
        results_published=True,
        review_mode=ReviewMode.AFTER_CLOSE,
        certificate=True,  # never expires
    ),
    SeedExam(
        "Kiểm tra năng lực: Kỹ năng đàm phán",
        "dam-phan-voi-khach-hang",
        "dam-phan-voi-khach-hang",
        open_in_days=-40,
        close_in_days=-30,
        duration_minutes=40,
        to_learner=True,
        extra_attempts=1,
    ),
    SeedExam(
        "Kiểm tra hội nhập nhân viên mới",
        None,
        "quy-tac-ung-xu",
        open_in_days=-3,
        close_in_days=1,
        duration_minutes=15,
        to_learner=True,
    ),
    SeedExam(
        "Sát hạch nội quy lao động 2026",
        None,
        "quy-tac-ung-xu",
        open_in_days=-3,
        close_in_days=4,
        duration_minutes=30,
        max_attempts=2,
        questions=ALL_KINDS,
        to_learner=True,
        attempts=(
            SeedAttempt(ExamAttemptStatus.GRADED, 2, right=3),
            SeedAttempt(ExamAttemptStatus.GRADED, 1, right=5),
        ),
        results_published=True,
        review_mode=ReviewMode.IMMEDIATE,
        certificate=True,
        certificate_months=24,
    ),
    SeedExam(
        "Kiểm tra kiến thức: An toàn thông tin cơ bản",
        None,
        "quy-tac-ung-xu",
        open_in_days=-1,
        close_in_days=6,
        duration_minutes=20,
        max_attempts=3,
        questions=ALL_KINDS,
        to_learner=True,
    ),
    # Not in the dev learner's list: a draft, and an exam for another department.
    SeedExam(
        "Kiểm tra cuối khóa: SQL cơ bản (nháp)",
        "sql-co-ban",
        "sql-co-ban",
        open_in_days=10,
        close_in_days=11,
        duration_minutes=60,
        to_learner=True,
        status=ExamStatus.DRAFT,
    ),
    SeedExam(
        "Sát hạch vận hành Kubernetes",
        "van-hanh-kubernetes",
        "van-hanh-kubernetes",
        open_in_days=-1,
        close_in_days=2,
        duration_minutes=90,
        to_department="CNTT",
    ),
]


async def seed_exams(db: AsyncSession) -> int:
    """Adds the exams that are missing and commits; returns how many were created."""
    users = {
        u.email: u
        for u in await db.scalars(select(User).where(User.email.in_([LEARNER, INSTRUCTOR])))
    }
    learner, instructor = users[LEARNER], users[INSTRUCTOR]
    existing = set(await db.scalars(select(Exam.title)))
    courses = {c.slug: c for c in await db.scalars(select(Course))}
    departments = {d.code: d for d in await db.scalars(select(Department))}
    now = datetime.now(UTC).replace(second=0, microsecond=0)

    def at(days: float | None) -> datetime | None:
        return None if days is None else now + timedelta(days=days)

    # As the instructor would set them (UC-20), for databases seeded before UC-13.
    by_title = {seed.title: seed for seed in EXAMS}
    for exam_row in await db.scalars(select(Exam).where(Exam.title.in_(by_title))):
        exam_row.issues_certificate = by_title[exam_row.title].certificate
        exam_row.certificate_validity_months = by_title[exam_row.title].certificate_months

    created = 0
    for seed in EXAMS:
        if seed.title in existing:
            continue
        created += 1
        course = courses[seed.course] if seed.course else None
        published = seed.status != ExamStatus.DRAFT
        exam = Exam(
            id=uuid7(),
            course_id=course.id if course else None,
            title=seed.title,
            status=seed.status,
            open_at=at(seed.open_in_days),
            close_at=at(seed.close_in_days),
            duration_minutes=seed.duration_minutes,
            max_attempts=seed.max_attempts,
            grading_method=ExamGradingMethod.HIGHEST,
            pass_score_pct=Decimal(70),
            require_seb=seed.require_seb,
            seb_config_key=DEV_SEB_CONFIG_KEY if seed.require_seb else None,
            results_published_at=now if seed.results_published else None,
            review_mode=seed.review_mode,
            issues_certificate=seed.certificate,
            certificate_validity_months=seed.certificate_months,
            created_by=instructor.id,
            published_at=now - timedelta(days=45) if published else None,
        )
        db.add(exam)
        await db.flush()

        bank = courses[seed.bank]
        fixed: list[Question] = []
        for position, question in enumerate(seed.questions, 1):
            fixed.append(await _exam_question(db, bank, question, instructor, None))
            db.add(ExamQuestion(exam_id=exam.id, question_id=fixed[-1].id, position=position))
        if seed.random_from:
            name, pool, count = seed.random_from
            topic = await db.scalar(
                select(Topic).where(Topic.course_id == bank.id, Topic.name == name)
            )
            if topic is None:
                topic = Topic(id=uuid7(), course_id=bank.id, name=name, created_by=instructor.id)
                db.add(topic)
                await db.flush()
                for question in pool:
                    await _exam_question(db, bank, question, instructor, topic)
            db.add(ExamRule(id=uuid7(), exam_id=exam.id, topic_id=topic.id, question_count=count))

        if seed.to_learner:
            db.add(ExamAssignee(id=uuid7(), exam_id=exam.id, user_id=learner.id))
        if seed.to_department:
            department = departments[seed.to_department]
            db.add(ExamAssignee(id=uuid7(), exam_id=exam.id, department_id=department.id))
        if seed.to_course:
            target = courses[seed.to_course]
            db.add(ExamAssignee(id=uuid7(), exam_id=exam.id, course_id=target.id))
        if seed.final_exam and course:
            course.final_exam_id = exam.id
        if seed.extra_attempts:
            db.add(
                ExamOverride(
                    id=uuid7(),
                    exam_id=exam.id,
                    user_id=learner.id,
                    extra_attempts=seed.extra_attempts,
                    reason="Nghỉ phép đúng ngày thi",
                    granted_by=instructor.id,
                )
            )
        for no, attempt in enumerate(seed.attempts, 1):
            started = now - timedelta(days=attempt.days_ago)
            done = attempt.status != ExamAttemptStatus.IN_PROGRESS
            # Every sample question is worth 1 point. A submitted attempt was given the fixed
            # questions only, so its score is over them.
            total = Decimal(len(fixed))
            score = Decimal(attempt.right) if done else None
            attempt_id = uuid7()
            db.add(
                ExamAttempt(
                    id=attempt_id,
                    exam_id=exam.id,
                    user_id=learner.id,
                    attempt_no=no,
                    status=attempt.status,
                    started_at=started,
                    deadline_at=started + timedelta(minutes=seed.duration_minutes),
                    submitted_at=started + timedelta(minutes=seed.duration_minutes - 5)
                    if done
                    else None,
                    score=score,
                    max_score=total,
                    passed=(
                        score * 100 >= exam.pass_score_pct * total if score is not None else None
                    ),
                )
            )
            await db.flush()
            # Its paper: the fixed questions, in order (UC-11 4b; the review of UC-12).
            for position, (given, seeded) in enumerate(zip(fixed, seed.questions, strict=True), 1):
                assert given.current_version_id is not None
                db.add(
                    ExamAttemptQuestion(
                        attempt_id=attempt_id,
                        position=position,
                        question_id=given.id,
                        question_version_id=given.current_version_id,
                        points=Decimal(1),
                        option_order=[f"o{i}" for i in range(1, len(seeded.options) + 1)] or None,
                    )
                )
            if done:
                await db.flush()
                for position, seeded in enumerate(seed.questions, 1):
                    right = position <= attempt.right
                    db.add(
                        ExamAnswer(
                            attempt_id=attempt_id,
                            position=position,
                            response=_response(seeded, right=right),
                            saved_at=started + timedelta(minutes=position),
                            is_correct=right,
                            auto_score=Decimal(1 if right else 0),
                        )
                    )
        await db.flush()
    await _add_certificates(db, learner)
    await db.commit()
    return created


async def _add_certificates(db: AsyncSession, learner: User) -> None:
    """The certificates of the exams the dev learner passed, issued when the results were
    published (UC-13)."""
    passed = await db.execute(
        select(Exam, ExamAttempt)
        .join(ExamAttempt, ExamAttempt.exam_id == Exam.id)
        .where(
            ExamAttempt.user_id == learner.id,
            ExamAttempt.status == ExamAttemptStatus.GRADED,
            ExamAttempt.passed.is_(True),
            Exam.issues_certificate,
            Exam.results_published_at.is_not(None),
        )
        .order_by(ExamAttempt.submitted_at)
    )
    for exam, attempt in passed:
        assert exam.results_published_at is not None and attempt.submitted_at is not None
        at = max(exam.results_published_at, attempt.submitted_at)
        await certificates.issue_for_exam(db, exam, attempt, at)


async def _exam_question(
    db: AsyncSession,
    course: Course,
    seed: SeedQuestion,
    instructor: User,
    topic: Topic | None,
) -> Question:
    """An APPROVED exam question with one version, in the course's bank."""
    question = Question(
        id=uuid7(),
        course_id=course.id,
        type=seed.type,
        usage=QuestionUsage.EXAM,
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
    if topic:
        db.add(QuestionTopic(question_id=question.id, topic_id=topic.id))
    return question


def _response(seed: SeedQuestion, *, right: bool) -> dict[str, list[str] | str] | None:
    """A sample answer, right or wrong; a wrong text answer is left blank (no grading by
    hand needed)."""
    if not seed.options:
        return {"textAnswer": seed.accepted[0]} if right else None
    keys = [chr(ord("A") + i) for i, (_, ok) in enumerate(seed.options) if ok == right]
    if not right:
        keys = keys[:1]
    return {"selectedKeys": keys}
