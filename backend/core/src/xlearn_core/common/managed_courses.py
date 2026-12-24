"""The courses an instructor manages (UC-15). Shared by the Courses module (editing), the
Learning module (learners of a course) and the Lessons module (previewing, editing).

Two levels since 22/12/2026: whoever teaches a course (``managed_by``) writes its content; only
its owner, the training manager in charge (``owned_by``), creates, deletes, archives and
publishes it, invites its instructors and assigns its learners. An admin passes both."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ColumnElement, and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import draft_outline
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    ContentStatus,
    Course,
    CourseInstructor,
    CoursePublishRequest,
    CourseStatus,
    Lesson,
    Module,
    PublishRequestStatus,
)
from xlearn_core.common.slide_decks import waits_for_publishing
from xlearn_shared.problem import ProblemError


def managed_by(user: CurrentUser) -> ColumnElement[bool]:
    """Courses the user may manage: the ones they teach, or all for an admin (2.1)."""
    if "ADMIN" in user.roles:
        return Course.deleted_at.is_(None)
    return and_(
        Course.deleted_at.is_(None),
        Course.id.in_(
            select(CourseInstructor.course_id).where(CourseInstructor.user_id == user.user_id)
        ),
    )


def owned_by(user: CurrentUser) -> ColumnElement[bool]:
    """Courses the user owns, or all for an admin (22/12/2026)."""
    if "ADMIN" in user.roles:
        return Course.deleted_at.is_(None)
    return and_(
        Course.deleted_at.is_(None),
        Course.id.in_(
            select(CourseInstructor.course_id).where(
                CourseInstructor.user_id == user.user_id, CourseInstructor.is_owner
            )
        ),
    )


def visible_to(user: CurrentUser) -> ColumnElement[bool]:
    """Courses the user may list and preview: a training manager sees every course, to follow
    the others' (22/12/2026); anyone else those they teach."""
    if {"TRAINING_MANAGER", "ADMIN"} & user.roles:
        return Course.deleted_at.is_(None)
    return managed_by(user)


def not_owner() -> ProblemError:
    return ProblemError(
        403, "NOT_COURSE_OWNER", "Chỉ quản lý đào tạo phụ trách khóa mới làm được việc này"
    )


async def owns(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> bool:
    if "ADMIN" in user.roles:
        return True
    return bool(
        await db.scalar(
            select(
                exists().where(
                    CourseInstructor.course_id == course_id,
                    CourseInstructor.user_id == user.user_id,
                    CourseInstructor.is_owner,
                )
            )
        )
    )


async def owned_course(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, *, lock: bool = False
) -> Course:
    """404 for a course the user does not teach, 403 NOT_COURSE_OWNER for one they teach but
    do not own."""
    course = await managed_course(db, user, course_id, lock=lock)
    if not await owns(db, user, course.id):
        raise not_owner()
    return course


async def managed_course(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, *, lock: bool = False
) -> Course:
    """A course the user does not manage answers 404, like one that does not exist. ``lock``
    holds it until commit."""
    query = select(Course).where(Course.id == course_id, managed_by(user))
    if lock:
        # FOR UPDATE also holds back a learner joining at the same time (foreign key).
        query = query.with_for_update(of=Course)
    course: Course | None = await db.scalar(query)
    if course is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy khóa học")
    return course


async def lock_content(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> Course:
    """The course, for changing its chapters and lessons: one writer at a time. Learners may
    still finish it meanwhile (a certificate only needs the key of the row), which ``lock`` of
    managed_course would hold back, and could deadlock with."""
    course: Course | None = await db.scalar(
        select(Course)
        .where(Course.id == course_id, managed_by(user))
        .with_for_update(of=Course, key_share=True)
    )
    if course is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy khóa học")
    return course


async def pending_request(db: AsyncSession, course_id: uuid.UUID) -> CoursePublishRequest | None:
    request: CoursePublishRequest | None = await db.scalar(
        select(CoursePublishRequest).where(
            CoursePublishRequest.course_id == course_id,
            CoursePublishRequest.status == PublishRequestStatus.PENDING,
        )
    )
    return request


async def lock_for_editing(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> Course:
    """``lock_content``, for changing the chapters and lessons, or the information of the
    course: refused while a request to publish them waits (409 PUBLISH_REQUEST_PENDING), so the
    owner publishes what was asked for (22/12 and 24/12/2026). The question bank stays open."""
    course = await lock_content(db, user, course_id)
    await refuse_while_pending(db, course)
    return course


async def refuse_while_pending(db: AsyncSession, course: Course) -> None:
    if await pending_request(db, course.id):
        raise ProblemError(
            409,
            "PUBLISH_REQUEST_PENDING",
            "Khóa học đang chờ duyệt xuất bản, rút yêu cầu để sửa tiếp",
        )


async def managed_lesson(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID, *, visible: bool = False
) -> Lesson:
    """A lesson of a course the user manages, published or not; archived ones are gone, and
    those the next publishing takes away.
    ``visible``: of any course the user may preview (``visible_to``)."""
    lesson: Lesson | None = await db.scalar(
        select(Lesson)
        .join(Module, Module.id == Lesson.module_id)
        .join(Course, Course.id == Lesson.course_id)
        .where(
            Lesson.id == lesson_id,
            Lesson.status != ContentStatus.ARCHIVED,
            Module.status != ContentStatus.ARCHIVED,
            visible_to(user) if visible else managed_by(user),
        )
    )
    if lesson is None or await draft_outline.place_of(db, lesson) is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy bài học")
    return lesson


def has_unpublished_changes() -> ColumnElement[bool]:
    """Of a lesson: not published yet, or with newer content than learners see."""
    return or_(
        Lesson.status == ContentStatus.DRAFT,
        and_(
            Lesson.draft_revision_id.is_not(None),
            Lesson.draft_revision_id.is_distinct_from(Lesson.published_revision_id),
        ),
        Lesson.draft_video_id.is_not(None),
        Lesson.draft_allow_seek_forward.is_not(None),
        Lesson.draft_checkpoints.is_not(None),
        Lesson.draft_quiz.is_not(None),
        Lesson.draft_attachments.is_not(None),
        waits_for_publishing(),
    )


async def differs_from_published(db: AsyncSession, course: Course) -> bool:
    """Whether publishing the course again would change something. Never of a draft course."""
    await db.flush()
    if course.status == CourseStatus.DRAFT:
        return False
    if course.draft_outline is not None or course.draft_info is not None:
        return True
    return bool(
        await db.scalar(
            select(
                exists().where(
                    Lesson.course_id == course.id,
                    Lesson.status != ContentStatus.ARCHIVED,
                    has_unpublished_changes(),
                )
            )
        )
    )


async def content_changed(db: AsyncSession, course: Course) -> datetime:
    """After any change to the course, before the commit. Returns the time by the database's
    clock."""
    course.has_unpublished_changes = await differs_from_published(db, course)
    now: datetime = (await db.scalars(select(func.clock_timestamp()))).one()
    course.updated_at = now
    await db.flush()
    return now
