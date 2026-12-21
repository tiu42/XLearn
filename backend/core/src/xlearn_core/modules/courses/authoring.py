"""Managing courses (UC-15 steps 1, 2 and 4, 6c). Copying one is in duplication.py, who
teaches it in instructors.py, publishing in publishing.py, its learners in the Learning module.

Changes to the information of a published course reach learners at once: only lessons have a
draft (21/12/2026, replaces UC-15 6b for these fields).
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
import uuid
from datetime import UTC, datetime

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import course_covers, storage
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    CompletionRule,
    Course,
    CourseInstructor,
    CourseStatus,
    MediaAsset,
    MediaKind,
    MediaStatus,
    SelfEnrollScope,
)
from xlearn_core.common.lesson_completion import recount_course
from xlearn_core.common.managed_courses import lock_content, managed_by, managed_course
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.modules.courses import authoring_repository as repository
from xlearn_core.modules.courses.authoring_repository import AuthoringFilter, LearnerCounts
from xlearn_core.modules.courses.authoring_schemas import (
    AuthoringCourse,
    AuthoringCourseRow,
    AuthoringCoursesPage,
    AuthoringCourseStats,
    AuthoringInstructor,
    CourseExamRef,
    CourseInput,
    CoursePatch,
    CourseStatusCounts,
)
from xlearn_core.modules.courses.repository import list_instructors
from xlearn_core.modules.courses.schemas import CourseDetail
from xlearn_core.modules.courses.service import preview_course
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError

# Fields copied as sent; department_ids and code need more work.
_PLAIN_FIELDS = CoursePatch.model_fields.keys() - {"department_ids", "code"}
_MAX_SLUG = 150  # of 160: leaves room for "-2"


def etag(updated_at: datetime) -> str:
    """Changes with every write to the course (optimistic locking, 8.1)."""
    return f'"{updated_at.astimezone(UTC).isoformat()}"'


def check_version(course: Course, if_match: str) -> None:
    if if_match.removeprefix("W/") != etag(course.updated_at):
        raise ProblemError(412, "PRECONDITION_FAILED", "Khóa học vừa được sửa ở nơi khác")


def _invalid(field: str, code: str) -> ProblemError:
    return ProblemError(
        400,
        "VALIDATION_FAILED",
        "Dữ liệu không hợp lệ",
        errors=[FieldError(field=field, code=code)],
    )


# ---------- Reading


async def list_courses(
    db: AsyncSession, user: CurrentUser, flt: AuthoringFilter, *, cursor: str | None, limit: int
) -> AuthoringCoursesPage:
    managed = managed_by(user)
    rows, counts = await repository.list_courses(
        db,
        managed,
        flt,
        cursor=Cursor.decode(cursor) if cursor else None,
        limit=limit + 1,  # one extra row tells whether there is a next page
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    ids = [r.course.id for r in rows]
    lessons = await repository.count_lessons(db, ids)
    learners = await repository.count_learners(db, ids)
    questions = await repository.count_approved_questions(db, ids)
    covers = await course_covers.cover_urls(db, [r.course for r in rows])
    items = []
    for r in rows:
        course, learning = r.course, learners.get(r.course.id, LearnerCounts())
        items.append(
            AuthoringCourseRow(
                id=course.id,
                code=course.code,
                title=course.title,
                cover_url=covers.get(course.id),
                category_name=r.category_name,
                lesson_count=lessons.get(course.id, 0),
                status=course.status,
                has_unpublished_changes=course.has_unpublished_changes,
                self_enroll_enabled=course.self_enroll_enabled,
                learner_count=learning.total,
                assigned_count=learning.assigned,
                completed_pct=learning.completed_pct,
                approved_question_count=questions.get(course.id, 0),
                updated_at=course.updated_at,
            )
        )
    total = sum(counts.values())
    return AuthoringCoursesPage(
        items=items,
        page=PageInfo(
            next_cursor=rows[-1].cursor.encode() if has_more else None, has_more=has_more
        ),
        total_count=counts.get(flt.status, 0) if flt.status else total,
        counts=CourseStatusCounts(
            all=total,
            published=counts.get(CourseStatus.PUBLISHED, 0),
            draft=counts.get(CourseStatus.DRAFT, 0),
            archived=counts.get(CourseStatus.ARCHIVED, 0),
        ),
        stats=await _stats(db, managed),
    )


async def _stats(db: AsyncSession, managed: ColumnElement[bool]) -> AuthoringCourseStats:
    """The four figures above the list, whatever its filters. Learners and completion are
    those of the published courses; the rate is the average of the courses' rates."""
    states = await repository.list_managed_states(db, managed)
    published = [id_ for id_, status, _ in states if status == CourseStatus.PUBLISHED]
    active, assigned = await repository.count_active(db, published)
    learners = await repository.count_learners(db, published)
    rates = [rate for c in learners.values() if (rate := c.completed_pct) is not None]
    return AuthoringCourseStats(
        published_count=len(published),
        unpublished_changes_count=sum(
            1 for _, status, changes in states if changes and status == CourseStatus.PUBLISHED
        ),
        draft_count=sum(1 for _, status, _ in states if status == CourseStatus.DRAFT),
        active_learner_count=active,
        active_assigned_count=assigned,
        completed_pct=round(sum(rates) / len(rates), 1) if rates else None,
    )


async def view_of(db: AsyncSession, user: CurrentUser, course: Course) -> AuthoringCourse:
    learners = await repository.count_learners(db, [course.id])
    questions = await repository.count_approved_questions(db, [course.id])
    instructors = await list_instructors(db, course.id)
    owner_id = next((user_.id for user_, _, is_owner in instructors if is_owner), None)
    return AuthoringCourse(
        id=course.id,
        slug=course.slug,
        code=course.code,
        title=course.title,
        short_description=course.short_description,
        description=course.description,
        cover_url=(await course_covers.cover_urls(db, [course])).get(course.id),
        category_id=course.category_id,
        level=course.level,
        estimated_minutes=course.estimated_minutes,
        status=course.status,
        has_unpublished_changes=course.has_unpublished_changes,
        published_at=course.published_at,
        updated_at=course.updated_at,
        self_enroll_enabled=course.self_enroll_enabled,
        self_enroll_scope=course.self_enroll_scope,
        department_ids=await repository.list_department_ids(db, course.id),
        completion_rule=course.completion_rule,
        final_exam_id=course.final_exam_id,
        exams=[
            CourseExamRef(id=e.id, title=e.title, status=e.status)
            for e in await repository.list_exams(db, course.id)
        ],
        issues_certificate=course.issues_certificate,
        certificate_validity_months=course.certificate_validity_months,
        instructors=[
            AuthoringInstructor(
                id=u.id,
                full_name=u.full_name,
                email=u.email,
                department_name=department,
                is_owner=is_owner,
            )
            for u, department, is_owner in instructors
        ],
        can_manage_instructors="ADMIN" in user.roles or user.user_id == owner_id,
        approved_question_count=questions.get(course.id, 0),
        learner_count=learners.get(course.id, LearnerCounts()).total,
        can_delete=not await repository.is_used(db, course.id),
    )


async def get_course(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> AuthoringCourse:
    return await view_of(db, user, await managed_course(db, user, course_id))


async def preview(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> CourseDetail:
    """UC-15 step 5, whatever the status of the course. Nothing is written."""
    course = await managed_course(db, user, course_id)
    return await preview_course(db, course, user.user_id)


# ---------- Creating and editing


async def save(db: AsyncSession, user: CurrentUser, course: Course) -> AuthoringCourse:
    # Set explicitly: a change of departments alone must count as well, and the ETag needs the
    # value. By the database's clock, like every other write to the row.
    course.updated_at = (await db.scalars(select(func.clock_timestamp()))).one()
    await db.flush()
    view = await view_of(db, user, course)
    await db.commit()
    return view


def slugify(title: str) -> str:
    """'Bảo mật & Đào tạo' gives 'bao-mat-dao-tao'."""
    plain = unicodedata.normalize("NFD", title.lower().replace("đ", "d"))
    slug = re.sub(r"[^a-z0-9]+", "-", plain.encode("ascii", "ignore").decode())
    slug = slug.strip("-")[:_MAX_SLUG].strip("-")
    return slug if len(slug) >= 3 else "khoa-hoc"


async def new_slug(db: AsyncSession, title: str) -> str:
    """Kept for good: renaming the course does not break links to it."""
    base = slugify(title)
    taken = await repository.slugs_like(db, base)
    slug, n = base, 1
    while slug in taken:
        n += 1
        slug = f"{base}-{n}"
    return slug


async def new_code(db: AsyncSession) -> str:
    """The next K0001, K0002… (as given to the courses that had no code)."""
    taken = await repository.generated_codes(db)
    n = len(taken) + 1
    while f"K{n:04d}" in taken:
        n += 1
    return f"K{n:04d}"


async def _check_code(db: AsyncSession, code: str) -> None:
    if await repository.code_taken(db, code):
        raise ProblemError(409, "COURSE_CODE_TAKEN", "Mã khóa học đã được dùng")


async def _apply(db: AsyncSession, course: Course, patch: CoursePatch) -> None:
    """Copies what was sent, then checks what depends on several fields."""
    sent = patch.model_fields_set
    if patch.category_id and not await repository.category_exists(db, patch.category_id):
        raise _invalid("categoryId", "NOT_FOUND")
    for name in _PLAIN_FIELDS & sent:
        value = getattr(patch, name)
        setattr(course, name, None if value == "" else value)  # an emptied text is none

    if course.completion_rule in (None, CompletionRule.ALL_LESSONS):  # None: a new course
        course.final_exam_id = None
    elif sent & {"completion_rule", "final_exam_id"}:
        if course.final_exam_id is None:
            raise _invalid("finalExamId", "REQUIRED")
        if course.final_exam_id not in {e.id for e in await repository.list_exams(db, course.id)}:
            raise _invalid("finalExamId", "NOT_FOUND")
    if not course.issues_certificate:
        course.certificate_validity_months = None


async def _apply_departments(db: AsyncSession, course: Course, patch: CoursePatch) -> None:
    """Departments are kept only while the scope is DEPARTMENTS (Q-13)."""
    if not patch.model_fields_set & {
        "department_ids",
        "self_enroll_scope",
        "self_enroll_enabled",
    }:
        return
    wanted: set[uuid.UUID] = set()
    if course.self_enroll_scope == SelfEnrollScope.DEPARTMENTS:
        if patch.department_ids is None:
            wanted = set(await repository.list_department_ids(db, course.id))
        else:
            wanted = set(patch.department_ids)
            if await repository.count_departments(db, wanted) != len(wanted):
                raise _invalid("departmentIds", "NOT_FOUND")
        if course.self_enroll_enabled and not wanted:
            raise _invalid("departmentIds", "REQUIRED")
    await repository.set_departments(db, course.id, wanted)


async def create_course(db: AsyncSession, user: CurrentUser, data: CourseInput) -> AuthoringCourse:
    """A draft; the creator teaches it and owns it (UC-15 step 2)."""
    await repository.lock_names(db)
    if data.code:
        await _check_code(db, data.code)
    course = Course(
        id=uuid7(),
        slug=await new_slug(db, data.title),
        code=data.code or await new_code(db),
        status=CourseStatus.DRAFT,
        created_by=user.user_id,
    )
    await _apply(db, course, data)
    db.add(course)
    await db.flush()
    await db.refresh(course)  # the defaults the database filled in
    db.add(
        CourseInstructor(
            course_id=course.id, user_id=user.user_id, is_owner=True, assigned_by=user.user_id
        )
    )
    await _apply_departments(db, course, data)
    return await save(db, user, course)


async def update_course(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, patch: CoursePatch, if_match: str
) -> AuthoringCourse:
    if patch.code:
        await repository.lock_names(db)  # before the row, in the same order everywhere
    course = await lock_content(db, user, course_id)
    check_version(course, if_match)
    if patch.code and patch.code != course.code:
        await _check_code(db, patch.code)
        course.code = patch.code
    rule = (course.completion_rule, course.final_exam_id)
    await _apply(db, course, patch)
    await _apply_departments(db, course, patch)
    if (course.completion_rule, course.final_exam_id) != rule:
        # Some learners may already meet the new rule, and nothing else would tell (UC-20).
        await recount_course(db, course, datetime.now(UTC))
    return await save(db, user, course)


# ---------- Cover


async def set_cover(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: bytes
) -> AuthoringCourse:
    # Asked first without a lock: preparing an image is slow and must not hold the row.
    await managed_course(db, user, course_id)
    await db.rollback()
    try:
        image = await run_in_threadpool(course_covers.prepare, data)
    except course_covers.InvalidCoverError as exc:
        raise ProblemError(422, exc.code, "Không dùng được ảnh này làm ảnh bìa") from exc
    digest = hashlib.sha256(image).hexdigest()
    key = f"covers/{course_id}/{digest[:16]}.webp"
    await run_in_threadpool(storage.upload, key, image, course_covers.MIME_TYPE)

    course = await managed_course(db, user, course_id, lock=True)
    asset = await db.scalar(select(MediaAsset).where(MediaAsset.storage_key == key))
    if asset is None:
        asset = MediaAsset(
            id=uuid7(),
            kind=MediaKind.IMAGE,
            storage_key=key,
            mime_type=course_covers.MIME_TYPE,
            size_bytes=len(image),
            checksum_sha256=digest,
            status=MediaStatus.READY,
            uploaded_by=user.user_id,
        )
        db.add(asset)
        await db.flush()
    course.cover_image_id = asset.id
    return await save(db, user, course)


async def remove_cover(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID
) -> AuthoringCourse:
    """The file stays in storage, so the links given out keep working until they expire."""
    course = await managed_course(db, user, course_id, lock=True)
    course.cover_image_id = None
    return await save(db, user, course)


# ---------- Archiving and deleting


async def archive_course(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID
) -> AuthoringCourse:
    """Out of the catalog and closed to study; learners keep their history (UC-15 6c)."""
    course = await managed_course(db, user, course_id, lock=True)
    if course.status == CourseStatus.DRAFT:
        raise ProblemError(409, "COURSE_NOT_PUBLISHED", "Khóa học chưa xuất bản")
    if course.status == CourseStatus.ARCHIVED:
        return await view_of(db, user, course)
    course.status = CourseStatus.ARCHIVED
    course.archived_at = datetime.now(UTC)
    return await save(db, user, course)


async def unarchive_course(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID
) -> AuthoringCourse:
    """Back to published: only published courses are ever archived (21/12/2026)."""
    course = await managed_course(db, user, course_id, lock=True)
    if course.status == CourseStatus.DRAFT:
        raise ProblemError(409, "COURSE_NOT_PUBLISHED", "Khóa học chưa xuất bản")
    if course.status == CourseStatus.PUBLISHED:
        return await view_of(db, user, course)
    course.status = CourseStatus.PUBLISHED
    course.archived_at = None
    return await save(db, user, course)


async def delete_course(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> None:
    course = await managed_course(db, user, course_id, lock=True)
    if await repository.is_used(db, course.id):
        raise ProblemError(
            409, "COURSE_IN_USE", "Khóa học đã có người học hoặc kỳ thi, chỉ lưu trữ được"
        )
    now = datetime.now(UTC)
    course.status = CourseStatus.ARCHIVED
    course.archived_at = course.archived_at or now
    course.deleted_at = now
    course.deleted_by = user.user_id
    await db.commit()
