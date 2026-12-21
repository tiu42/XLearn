"""The courses an instructor manages (UC-15). Shared by the Courses module (editing), the
Learning module (learners of a course) and the Lessons module (previewing, editing)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ColumnElement, and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    ContentStatus,
    Course,
    CourseInstructor,
    CourseStatus,
    Lesson,
    Module,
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


async def managed_lesson(db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID) -> Lesson:
    """A lesson of a course the user manages, published or not; archived ones are gone."""
    lesson: Lesson | None = await db.scalar(
        select(Lesson)
        .join(Module, Module.id == Lesson.module_id)
        .join(Course, Course.id == Lesson.course_id)
        .where(
            Lesson.id == lesson_id,
            Lesson.status != ContentStatus.ARCHIVED,
            Module.status != ContentStatus.ARCHIVED,
            managed_by(user),
        )
    )
    if lesson is None:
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
        waits_for_publishing(),
    )


async def content_changed(db: AsyncSession, course: Course) -> datetime:
    """After any change to the chapters and lessons, before the commit. Returns the time by the
    database's clock."""
    await db.flush()
    course.has_unpublished_changes = course.status != CourseStatus.DRAFT and bool(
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
    now: datetime = (await db.scalars(select(func.clock_timestamp()))).one()
    course.updated_at = now
    await db.flush()
    return now
