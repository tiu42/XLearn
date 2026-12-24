"""Course catalog (UC-02 step 2) and course detail (UC-03)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import attachments, draft_info, draft_outline, video_checkpoints
from xlearn_core.common.course_covers import cover_urls, signed_urls
from xlearn_core.common.course_queries import count_lessons, instructor_names
from xlearn_core.common.db.models.content import (
    ContentStatus,
    Course,
    CourseStatus,
    LessonType,
)
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus, ProgressStatus
from xlearn_core.common.due import due_state, today_in_vietnam
from xlearn_core.common.lesson_access import is_locked
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.modules.courses import repository
from xlearn_core.modules.courses.repository import CatalogFilter, CourseAccess
from xlearn_core.modules.courses.schemas import (
    CatalogPage,
    CategoryOut,
    CourseCard,
    CourseDetail,
    CourseDetailEnrollment,
    CourseInstructorRef,
    LessonOutline,
    ModuleOutline,
)
from xlearn_shared.problem import ProblemError


async def list_categories(db: AsyncSession) -> list[CategoryOut]:
    return [
        CategoryOut(
            id=c.id, parent_id=c.parent_id, name=c.name, slug=c.slug, sort_order=c.sort_order
        )
        for c in await repository.list_categories(db)
    ]


async def list_catalog(
    db: AsyncSession, user_id: uuid.UUID, flt: CatalogFilter, *, cursor: str | None, limit: int
) -> CatalogPage:
    rows, total = await repository.list_catalog(
        db,
        user_id,
        flt,
        cursor=Cursor.decode(cursor) if cursor else None,
        limit=limit + 1,  # one extra row tells whether there is a next page
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    ids = [r.course.id for r in rows]
    lessons = await count_lessons(db, ids)
    instructors = await instructor_names(db, ids)
    covers = await cover_urls(db, [r.course for r in rows])
    today = today_in_vietnam()
    return CatalogPage(
        items=[
            CourseCard(
                id=r.course.id,
                slug=r.course.slug,
                title=r.course.title,
                short_description=r.course.short_description,
                cover_url=covers.get(r.course.id),
                category_id=r.course.category_id,
                level=r.course.level,
                estimated_minutes=r.course.estimated_minutes,
                lesson_count=lessons.get(r.course.id, 0),
                instructor_names=instructors.get(r.course.id, []),
                enrolled=r.enrollment is not None,
                enrollment_type=r.enrollment.type if r.enrollment else None,
                progress_pct=float(r.enrollment.progress_pct) if r.enrollment else None,
                due_date=r.enrollment.due_date if r.enrollment else None,
                due_state=due_state(r.enrollment, today),
            )
            for r in rows
        ],
        page=PageInfo(
            next_cursor=rows[-1].cursor.encode() if has_more else None, has_more=has_more
        ),
        total_count=total,
    )


def _can_view(access: CourseAccess) -> bool:
    """Members also see an archived course (their history); a removed learner only a
    published one; everybody else what their catalog lists."""
    if access.enrollment is None:
        return access.self_enrollable
    if access.enrollment.status == EnrollmentStatus.REMOVED:
        return access.course.status == CourseStatus.PUBLISHED
    return access.course.status != CourseStatus.DRAFT


def resume_lesson_id(
    lessons: Sequence[LessonOutline], last_lesson_id: uuid.UUID | None
) -> uuid.UUID | None:
    """Where "Tiếp tục học" goes: the last opened lesson while it is unfinished, else the
    next open lesson after it, else the first open one. With nothing left: the first lesson."""
    if not lessons:
        return None
    last = next((i for i, lesson in enumerate(lessons) if lesson.id == last_lesson_id), 0)
    for lesson in (*lessons[last:], *lessons[:last]):
        if lesson.progress_status != ProgressStatus.COMPLETED and not lesson.locked:
            return lesson.id
    return lessons[0].id


async def get_course_by_slug(db: AsyncSession, user_id: uuid.UUID, slug: str) -> CourseDetail:
    # PostgreSQL text cannot hold NUL.
    access = None if "\x00" in slug else await repository.find_course(db, user_id, slug)
    if access is None or not _can_view(access):
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy khóa học")
    return await _detail(
        db,
        access.course,
        user_id,
        enrollment=access.enrollment,
        can_self_enroll=access.enrollment is None and access.self_enrollable,
    )


async def preview_course(db: AsyncSession, course: Course, user_id: uuid.UUID) -> CourseDetail:
    """The page as someone who may join sees it before joining, lessons not published yet
    included (UC-15 step 5). The caller has checked who asks. A draft video lesson shows no
    question count: only checkpoints learners see are counted."""
    return await _detail(
        db,
        course,
        user_id,
        enrollment=None,
        can_self_enroll=course.self_enroll_enabled,
        drafts=True,
    )


async def _detail(
    db: AsyncSession,
    course: Course,
    user_id: uuid.UUID,
    *,
    enrollment: Enrollment | None,
    can_self_enroll: bool,
    drafts: bool = False,
) -> CourseDetail:
    member = enrollment is not None and enrollment.status != EnrollmentStatus.REMOVED

    rows = [
        (
            draft_outline.of_module(module, []),
            draft_outline.of_lesson(lesson),
            lesson,
            module,
            state,
        )
        for module, lesson, state in await repository.list_outline(
            db, course.id, user_id, drafts=drafts
        )
    ]
    info = draft_info.published(course)
    files = None
    if drafts:
        info, files = draft_info.current(course), draft_info.draft_attachments(course)
        by_id = {row[1].id: row for row in rows}
        rows = [
            (module, item, *by_id[item.id][2:])
            for module in await draft_outline.current(db, course)
            for item in module.lessons
        ]
    question_counts = await repository.count_quiz_questions(db, course.id)
    question_counts |= await video_checkpoints.count_by_lesson(db, course.id)
    visible = {item.id for _, item, *_ in rows}
    completed = {
        item.id for _, item, *_, status in rows if member and status == ProgressStatus.COMPLETED
    }
    modules: list[ModuleOutline] = []
    for module, item, lesson, stored_in, status in rows:
        if not modules or modules[-1].id != module.id:
            modules.append(
                ModuleOutline(
                    id=module.id, title=module.title, is_default=module.is_default, lessons=[]
                )
            )
        # A prerequisite learners can no longer open must not block them for good.
        needs = item.prerequisite_lesson_id
        prerequisite = needs if needs in visible else None
        modules[-1].lessons.append(
            LessonOutline(
                id=lesson.id,
                title=item.title,
                type=lesson.type,
                is_required=item.is_required,
                is_draft=ContentStatus.DRAFT in (lesson.status, stored_in.status),
                estimated_minutes=item.estimated_minutes,
                question_count=question_counts.get(lesson.id, 0)
                if lesson.type in (LessonType.QUIZ, LessonType.VIDEO)
                else None,
                progress_status=(status or ProgressStatus.NOT_STARTED) if member else None,
                locked=is_locked(lesson.id, prerequisite, completed),
                prerequisite_lesson_id=prerequisite,
            )
        )
    lessons = [lesson for module in modules for lesson in module.lessons]

    return CourseDetail(
        id=course.id,
        slug=course.slug,
        title=info.title,
        short_description=info.short_description,
        description=info.description,
        cover_url=(await signed_urls(db, {course.id: info.cover_image_id})).get(course.id),
        level=info.level,
        estimated_minutes=info.estimated_minutes,
        published_at=course.published_at,
        self_enroll_enabled=course.self_enroll_enabled,
        self_enroll_scope=course.self_enroll_scope,
        can_self_enroll=can_self_enroll,
        completion_rule=info.completion_rule,
        issues_certificate=course.issues_certificate,
        certificate_validity_months=course.certificate_validity_months,
        lesson_count=len(lessons),
        quiz_count=sum(lesson.type == LessonType.QUIZ for lesson in lessons),
        instructors=[
            CourseInstructorRef(id=user.id, full_name=user.full_name, department_name=department)
            for user, department, _, _ in await repository.list_instructors(db, course.id)
        ],
        modules=modules,
        enrollment=CourseDetailEnrollment(
            id=enrollment.id,
            type=enrollment.type,
            status=enrollment.status,
            progress_pct=float(enrollment.progress_pct),
            completed_lesson_count=len(completed),
            due_date=enrollment.due_date,
            due_state=due_state(enrollment, today_in_vietnam()),
            enrolled_at=enrollment.enrolled_at,
            removed_at=enrollment.removed_at,
            resume_lesson_id=(
                resume_lesson_id(lessons, enrollment.last_lesson_id) if member else None
            ),
        )
        if enrollment
        else None,
        attachments=(
            await attachments.list_views(db, course_id=course.id, links=member or drafts)
            if files is None
            else await attachments.draft_views(db, files)
        ),
    )
