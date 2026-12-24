"""Asking the owner of a course to publish it (22/12/2026).

An instructor sends a request once the publishing check passes; while it waits nobody changes
the chapters and lessons (``lock_for_editing``), so the owner publishes what they looked at. The
owner approves it (publishing.py, which also approves it when they publish directly) or rejects
it with a reason; whoever teaches the course may withdraw it to go on editing."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, teaching_notices
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    Course,
    CoursePublishRequest,
    CourseStatus,
    PublishRequestStatus,
)
from xlearn_core.common.managed_courses import (
    lock_content,
    managed_by,
    not_owner,
    owns,
    pending_request,
)
from xlearn_core.modules.courses import publishing
from xlearn_core.modules.courses.authoring import view_of
from xlearn_core.modules.courses.authoring_schemas import (
    AuthoringCourse,
    PublishRejectInput,
    PublishRequestInput,
)
from xlearn_core.modules.courses.change_texts import change_text
from xlearn_core.modules.courses.publish_changes import changes
from xlearn_core.modules.courses.publish_check import Check, check
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import ProblemError


async def _now(db: AsyncSession) -> datetime:
    now: datetime = (await db.scalars(select(func.clock_timestamp()))).one()
    return now


async def request_publishing(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: PublishRequestInput
) -> AuthoringCourse:
    course = await lock_content(db, user, course_id)
    if course.status == CourseStatus.ARCHIVED:
        raise ProblemError(409, "COURSE_ARCHIVED", "Khóa học đang được lưu trữ")
    if await pending_request(db, course.id):
        raise ProblemError(409, "PUBLISH_REQUEST_PENDING", "Khóa học đã đang chờ duyệt")
    if course.status == CourseStatus.PUBLISHED and not course.has_unpublished_changes:
        raise ProblemError(409, "NOTHING_TO_PUBLISH", "Khóa học không có thay đổi nào để xuất bản")
    result = await check(db, course)
    publishing.refuse_if_blocked(result)
    heading, lines = await _what_changes(db, course, result)
    request = CoursePublishRequest(
        id=uuid7(),
        course_id=course.id,
        requested_by=user.user_id,
        requested_at=await _now(db),
        note=data.note or None,
        status=PublishRequestStatus.PENDING,
    )
    db.add(request)
    audit.record(
        db,
        user.user_id,
        "course.publish_request",
        "course",
        course.id,
        after={"requestId": str(request.id), "note": request.note},
    )
    await teaching_notices.publishing_requested(db, user, course, request.note, heading, lines)
    return await _done(db, user, course)


async def _what_changes(db: AsyncSession, course: Course, result: Check) -> tuple[str, list[str]]:
    """For the owner's notification: what learners would see change, or what a course they have
    never seen brings."""
    if course.status == CourseStatus.DRAFT:
        chapters = len({lesson.module_id for lesson in result.ready})
        return "Xuất bản lần đầu:", [f"{chapters} chương, {len(result.ready)} bài học"]
    lines = [change_text(change) for change in await changes(db, course, result)]
    return f"Những gì sẽ thay đổi ({len(lines)}):", lines


async def _pending(
    db: AsyncSession, user: CurrentUser, request_id: uuid.UUID
) -> tuple[Course, CoursePublishRequest]:
    """The request, of a course the user teaches (else 404), with its course held; 409
    REQUEST_NOT_PENDING once decided or withdrawn."""
    course_id = await db.scalar(
        select(CoursePublishRequest.course_id)
        .join(Course, Course.id == CoursePublishRequest.course_id)
        .where(CoursePublishRequest.id == request_id, managed_by(user))
    )
    if course_id is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy yêu cầu")
    course = await lock_content(db, user, course_id)
    request = await db.get(CoursePublishRequest, request_id, populate_existing=True)
    assert request is not None
    if request.status != PublishRequestStatus.PENDING:
        raise ProblemError(409, "REQUEST_NOT_PENDING", "Yêu cầu này đã được xử lý")
    return course, request


async def withdraw(db: AsyncSession, user: CurrentUser, request_id: uuid.UUID) -> AuthoringCourse:
    course, request = await _pending(db, user, request_id)
    now = await _now(db)  # before changing the row: reading flushes it
    request.status = PublishRequestStatus.WITHDRAWN
    request.decided_by = user.user_id
    request.decided_at = now
    audit.record(
        db,
        user.user_id,
        "course.publish_request.withdraw",
        "course",
        course.id,
        after={"requestId": str(request.id)},
    )
    await teaching_notices.publishing_withdrawn(db, user, course, request)
    return await _done(db, user, course)


async def reject(
    db: AsyncSession, user: CurrentUser, request_id: uuid.UUID, data: PublishRejectInput
) -> AuthoringCourse:
    course, request = await _pending(db, user, request_id)
    if not await owns(db, user, course.id):
        raise not_owner()
    now = await _now(db)  # before changing the row: reading flushes it
    request.status = PublishRequestStatus.REJECTED
    request.decided_by = user.user_id
    request.decided_at = now
    request.decision_note = data.note
    audit.record(
        db,
        user.user_id,
        "course.publish_request.reject",
        "course",
        course.id,
        after={"requestId": str(request.id), "note": data.note},
    )
    await teaching_notices.publishing_rejected(db, user, course, request)
    return await _done(db, user, course)


async def approve(
    db: AsyncSession, user: CurrentUser, request_id: uuid.UUID, data: PublishRequestInput
) -> AuthoringCourse:
    course, _ = await _pending(db, user, request_id)
    course_id = course.id
    await db.rollback()  # publishing takes its own locks, in its own order
    return await publishing.publish_course(
        db, user, course_id, request_id=request_id, note=data.note or None
    )


async def _done(db: AsyncSession, user: CurrentUser, course: Course) -> AuthoringCourse:
    await db.flush()
    view = await view_of(db, user, course)
    await db.commit()
    return view
