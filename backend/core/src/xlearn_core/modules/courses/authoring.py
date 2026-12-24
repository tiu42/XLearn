"""Managing courses (UC-15 steps 1, 2 and 4, 6c). Copying one is in duplication.py, who
teaches it in instructors.py, publishing in publishing.py, its learners in the Learning module.

Changes to the information of a published course wait for the next publishing, like those to
its lessons (UC-15 6b, common/draft_info.py). What only the owner decides, who may join and the
certificate, reaches learners at once (24/12/2026).
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Set
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import attachments, course_covers, draft_info
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    CompletionRule,
    Course,
    CourseInstructor,
    CourseLevel,
    CoursePublishRequest,
    CourseStatus,
    SelfEnrollScope,
)
from xlearn_core.common.draft_info import CourseInfo
from xlearn_core.common.instructors import CourseRole, view
from xlearn_core.common.managed_courses import (
    content_changed,
    differs_from_published,
    lock_content,
    lock_for_editing,
    managed_by,
    managed_course,
    not_owner,
    owned_course,
    owns,
    refuse_while_pending,
    visible_to,
)
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.modules.courses import authoring_repository as repository
from xlearn_core.modules.courses.authoring_repository import AuthoringFilter, LearnerCounts
from xlearn_core.modules.courses.authoring_schemas import (
    OWNER_FIELDS,
    AuthoringCourse,
    AuthoringCourseRow,
    AuthoringCoursesPage,
    AuthoringCourseStats,
    CourseAttachmentsInput,
    CourseExamRef,
    CourseInput,
    CoursePatch,
    CourseStatusCounts,
    PersonRef,
    PublishRequestView,
)
from xlearn_core.modules.courses.repository import list_instructors
from xlearn_core.modules.courses.schemas import CourseDetail
from xlearn_core.modules.courses.service import preview_course
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError

# Fields copied as sent; department_ids and code need more work.
_OWNER_FIELDS = OWNER_FIELDS - {"department_ids"}
_INFO_FIELDS = CoursePatch.model_fields.keys() - OWNER_FIELDS - {"code"}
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
    shown = visible_to(user) if flt.scope == "ALL" else managed
    rows, counts, waiting = await repository.list_courses(
        db,
        shown,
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
    roles = await repository.my_roles(db, user.user_id, ids)
    awaiting = await repository.awaiting_ids(db, ids)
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
                my_role=_role(user, roles.get(course.id)),
                awaiting_approval=course.id in awaiting,
            )
        )
    total = sum(counts.values())
    return AuthoringCoursesPage(
        items=items,
        page=PageInfo(
            next_cursor=rows[-1].cursor.encode() if has_more else None, has_more=has_more
        ),
        total_count=(
            waiting if flt.awaiting_approval else counts.get(flt.status, 0) if flt.status else total
        ),
        counts=CourseStatusCounts(
            all=total,
            published=counts.get(CourseStatus.PUBLISHED, 0),
            draft=counts.get(CourseStatus.DRAFT, 0),
            archived=counts.get(CourseStatus.ARCHIVED, 0),
            awaiting_approval=waiting,
        ),
        stats=await _stats(db, managed),
    )


def _role(user: CurrentUser, is_owner: bool | None) -> CourseRole | None:
    """An admin counts as the owner of every course."""
    if is_owner or "ADMIN" in user.roles:
        return "OWNER"
    return None if is_owner is None else "INSTRUCTOR"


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
    owner_id = next((user_.id for user_, _, is_owner, _ in instructors if is_owner), None)
    request = await repository.latest_request(db, course.id)
    info, files = draft_info.current(course), draft_info.draft_attachments(course)
    return AuthoringCourse(
        id=course.id,
        slug=course.slug,
        code=info.code,
        title=info.title,
        short_description=info.short_description,
        description=info.description,
        cover_url=(await course_covers.signed_urls(db, {course.id: info.cover_image_id})).get(
            course.id
        ),
        category_id=info.category_id,
        level=info.level,
        estimated_minutes=info.estimated_minutes,
        status=course.status,
        has_unpublished_changes=course.has_unpublished_changes,
        published_at=course.published_at,
        updated_at=course.updated_at,
        self_enroll_enabled=course.self_enroll_enabled,
        self_enroll_scope=course.self_enroll_scope,
        department_ids=await repository.list_department_ids(db, course.id),
        completion_rule=info.completion_rule,
        final_exam_id=info.final_exam_id,
        exams=[
            CourseExamRef(id=e.id, title=e.title, status=e.status)
            for e in await repository.list_exams(db, course.id)
        ],
        issues_certificate=course.issues_certificate,
        certificate_validity_months=course.certificate_validity_months,
        instructors=view(instructors),
        can_manage_instructors="ADMIN" in user.roles or user.user_id == owner_id,
        approved_question_count=questions.get(course.id, 0),
        learner_count=learners.get(course.id, LearnerCounts()).total,
        can_delete=not await repository.is_used(db, course.id),
        my_role=_role(user, user.user_id == owner_id) or "INSTRUCTOR",
        publish_request=_request_view(*request) if request else None,
        attachments=(
            await attachments.list_views(db, course_id=course.id, links=True)
            if files is None
            else await attachments.draft_views(db, files)
        ),
    )


def _request_view(
    request: CoursePublishRequest, requested_by: str, decided_by: str | None
) -> PublishRequestView:
    return PublishRequestView(
        id=request.id,
        status=request.status,
        requested_by=PersonRef(id=request.requested_by, full_name=requested_by),
        requested_at=request.requested_at,
        note=request.note,
        decided_by=(
            PersonRef(id=request.decided_by, full_name=decided_by)
            if request.decided_by and decided_by
            else None
        ),
        decided_at=request.decided_at,
        decision_note=request.decision_note,
    )


async def get_course(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> AuthoringCourse:
    return await view_of(db, user, await managed_course(db, user, course_id))


async def preview(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> CourseDetail:
    """UC-15 step 5, whatever the status of the course. Nothing is written. A training manager
    may preview any course (22/12/2026)."""
    course: Course | None = await db.scalar(
        select(Course).where(Course.id == course_id, visible_to(user))
    )
    if course is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy khóa học")
    return await preview_course(db, course, user.user_id)


# ---------- Creating and editing


async def save(db: AsyncSession, user: CurrentUser, course: Course) -> AuthoringCourse:
    # The time is set there explicitly: a change of departments alone must count as well, and
    # the ETag needs the value.
    await content_changed(db, course)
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


def _sent(patch: CoursePatch, names: Set[str]) -> dict[str, Any]:
    """An emptied text is none."""
    return {
        name: None if (value := getattr(patch, name)) == "" else value
        for name in names & patch.model_fields_set
    }


async def _with_patch(
    db: AsyncSession, course_id: uuid.UUID, info: CourseInfo, patch: CoursePatch
) -> CourseInfo:
    """What was sent on top of ``info``, checked where it depends on several fields."""
    if patch.category_id and not await repository.category_exists(db, patch.category_id):
        raise _invalid("categoryId", "NOT_FOUND")
    info = info.model_copy(update=_sent(patch, _INFO_FIELDS))
    if info.completion_rule == CompletionRule.ALL_LESSONS:
        return info.model_copy(update={"final_exam_id": None})
    if patch.model_fields_set & {"completion_rule", "final_exam_id"}:
        if info.final_exam_id is None:
            raise _invalid("finalExamId", "REQUIRED")
        if info.final_exam_id not in {e.id for e in await repository.list_exams(db, course_id)}:
            raise _invalid("finalExamId", "NOT_FOUND")
    return info


def _apply_owner_fields(course: Course, patch: CoursePatch) -> None:
    """At once, published or not."""
    for name, value in _sent(patch, _OWNER_FIELDS).items():
        setattr(course, name, value)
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
    course_id = uuid7()
    info = await _with_patch(
        db,
        course_id,
        CourseInfo(
            title=data.title,
            code=data.code or await new_code(db),
            short_description=None,
            description=None,
            category_id=data.category_id,
            level=CourseLevel.BASIC,
            estimated_minutes=None,
            completion_rule=CompletionRule.ALL_LESSONS,
            final_exam_id=None,
            cover_image_id=None,
        ),
        data,
    )
    course = Course(
        id=course_id,
        slug=await new_slug(db, data.title),
        status=CourseStatus.DRAFT,
        created_by=user.user_id,
        **info.model_dump(),
    )
    _apply_owner_fields(course, data)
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
    if not await owns(db, user, course.id) and await _owner_fields_changed(db, course, patch):
        raise not_owner()
    before = draft_info.current(course)
    info = await _with_patch(db, course.id, before, patch)
    if patch.code and patch.code != before.code:
        if patch.code != course.code:  # its own, given up in the draft, is still kept for it
            await _check_code(db, patch.code)
        info = info.model_copy(update={"code": patch.code})
    if info != before:
        await refuse_while_pending(db, course)
        draft_info.save(course, info)
    _apply_owner_fields(course, patch)
    await _apply_departments(db, course, patch)
    return await save(db, user, course)


async def _owner_fields_changed(db: AsyncSession, course: Course, patch: CoursePatch) -> bool:
    """Whether the patch changes what only the owner may (22/12/2026). The same values sent back
    by a whole form are no change."""
    for name in OWNER_FIELDS & patch.model_fields_set:
        value = getattr(patch, name)
        if name == "department_ids":
            if set(value or []) != set(await repository.list_department_ids(db, course.id)):
                return True
        elif value != getattr(course, name):
            return True
    return False


# ---------- Cover


async def set_cover(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: bytes
) -> AuthoringCourse:
    # Asked first without a lock: preparing an image is slow and must not hold the row.
    await managed_course(db, user, course_id)
    await db.rollback()
    cover = await course_covers.store(course_id, data)
    course = await lock_for_editing(db, user, course_id)
    return await _use_cover(db, user, course, await course_covers.asset_id(db, cover, user.user_id))


async def _use_cover(
    db: AsyncSession, user: CurrentUser, course: Course, image_id: uuid.UUID | None
) -> AuthoringCourse:
    info = draft_info.current(course)
    draft_info.save(course, info.model_copy(update={"cover_image_id": image_id}))
    return await save(db, user, course)


async def set_attachments(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: CourseAttachmentsInput
) -> AuthoringCourse:
    """The files of the course: part of its information, so invited instructors change them
    too and they wait for publishing with it (UC-15)."""
    course = await lock_for_editing(db, user, course_id)
    await attachments.check(db, user.user_id, course.id, data.items)
    draft = None
    if course.status == CourseStatus.DRAFT:
        await attachments.write(db, data.items, course_id=course.id)
    elif await attachments.differs(db, data.items, course_id=course.id):
        draft = attachments.dump(data.items)
    # Saved by themselves, leaving updated_at (the ETag) alone so an open form can still be
    # saved, like the video of a lesson.
    await _keep_version(db, course, draft_info=draft_info.with_attachments(course, draft))
    await _keep_version(
        db, course, has_unpublished_changes=await differs_from_published(db, course)
    )
    view = await view_of(db, user, course)
    await db.commit()
    return view


async def _keep_version(db: AsyncSession, course: Course, **values: Any) -> None:
    await db.execute(
        update(Course)
        .where(Course.id == course.id)
        .values(**values, updated_at=Course.updated_at)
        .execution_options(synchronize_session=False)
    )
    await db.refresh(course)


async def remove_cover(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID
) -> AuthoringCourse:
    """The file stays in storage, so the links given out keep working until they expire."""
    return await _use_cover(db, user, await lock_for_editing(db, user, course_id), None)


# ---------- Archiving and deleting


async def archive_course(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID
) -> AuthoringCourse:
    """Out of the catalog and closed to study; learners keep their history (UC-15 6c)."""
    course = await owned_course(db, user, course_id, lock=True)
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
    course = await owned_course(db, user, course_id, lock=True)
    if course.status == CourseStatus.DRAFT:
        raise ProblemError(409, "COURSE_NOT_PUBLISHED", "Khóa học chưa xuất bản")
    if course.status == CourseStatus.PUBLISHED:
        return await view_of(db, user, course)
    course.status = CourseStatus.PUBLISHED
    course.archived_at = None
    return await save(db, user, course)


async def delete_course(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> None:
    course = await owned_course(db, user, course_id, lock=True)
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
