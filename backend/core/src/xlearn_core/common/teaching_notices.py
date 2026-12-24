"""Telling the people who teach what happens to their courses and exams (24/12/2026): being
invited or put in charge, and the requests to publish. Nobody is told what they did themselves."""

from __future__ import annotations

import uuid
from collections.abc import Collection, Mapping

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import draft_info
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import Course, CourseInstructor, CoursePublishRequest
from xlearn_core.common.db.models.core import User
from xlearn_core.common.db.models.exam import Exam
from xlearn_core.common.notifications import MAX_BODY, NotificationType, notify, shorten

_MAX_NAME = 140  # what is left of a notification's title for that of a course or an exam
_MAX_NOTE = 300  # beside the changes; the course page shows the note in full
_MORE = "• … và {} thay đổi khác"


def _quoted(title: str) -> str:
    return f"“{shorten(title, _MAX_NAME)}”"


def _course_name(course: Course) -> str:
    return _quoted(draft_info.current(course).title)


def _course_link(course: Course) -> str:
    return f"/teach/courses/{course.id}/content"


async def _name_of(db: AsyncSession, user: CurrentUser) -> str:
    return (await db.scalars(select(User.full_name).where(User.id == user.user_id))).one()


def _newcomers(
    before: Mapping[uuid.UUID, bool], wanted: Mapping[uuid.UUID, bool], actor: uuid.UUID
) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    """Who now teaches and who now is in charge; values: whether they own it."""
    owners = [id_ for id_, owns in wanted.items() if owns and not before.get(id_)]
    invited = [id_ for id_, owns in wanted.items() if not owns and id_ not in before]
    return [i for i in invited if i != actor], [i for i in owners if i != actor]


async def course_instructors_changed(
    db: AsyncSession,
    user: CurrentUser,
    course: Course,
    before: Mapping[uuid.UUID, bool],
    wanted: Mapping[uuid.UUID, bool],
    *,
    request_waits: bool,
) -> None:
    invited, owners = _newcomers(before, wanted, user.user_id)
    if not invited and not owners:
        return
    by, name, link = await _name_of(db, user), _course_name(course), _course_link(course)
    await notify(
        db,
        invited,
        NotificationType.COURSE_INSTRUCTOR_ADDED,
        f"Bạn được mời giảng dạy khóa {name}",
        body=f"Người mời: {by}.",
        link=link,
    )
    await notify(
        db,
        owners,
        NotificationType.COURSE_OWNER_CHANGED,
        f"Bạn là người phụ trách khóa {name}",
        body=f"Người chuyển: {by}."
        + ("\nKhóa đang có yêu cầu duyệt nội dung chờ bạn xử lý." if request_waits else ""),
        link=link,
    )


async def exam_instructors_changed(
    db: AsyncSession,
    user: CurrentUser,
    exam: Exam,
    before: Mapping[uuid.UUID, bool],
    wanted: Mapping[uuid.UUID, bool],
) -> None:
    invited, owners = _newcomers(before, wanted, user.user_id)
    if not invited and not owners:
        return
    by, name, link = await _name_of(db, user), _quoted(exam.title), f"/teach/exams/{exam.id}"
    await notify(
        db,
        invited,
        NotificationType.EXAM_INSTRUCTOR_ADDED,
        f"Bạn được mời soạn đề và chấm kỳ thi {name}",
        body=f"Người mời: {by}.",
        link=link,
    )
    await notify(
        db,
        owners,
        NotificationType.EXAM_OWNER_CHANGED,
        f"Bạn là người phụ trách kỳ thi {name}",
        body=f"Người chuyển: {by}.",
        link=link,
    )


async def _owners(db: AsyncSession, course: Course) -> set[uuid.UUID]:
    return set(
        await db.scalars(
            select(CourseInstructor.user_id).where(
                CourseInstructor.course_id == course.id, CourseInstructor.is_owner
            )
        )
    )


def _with_list(text: str, heading: str, lines: Collection[str]) -> str:
    """As many of the lines as a notification holds, then how many are left."""
    if not lines:
        return text
    text += f"\n\n{heading}"
    items = [f"• {shorten(line, 200)}" for line in lines]
    for i, item in enumerate(items):
        left = len(items) - i - 1
        room = MAX_BODY - (len(_MORE.format(left)) + 1 if left else 0)
        if len(text) + 1 + len(item) > room:
            return f"{text}\n{_MORE.format(left + 1)}"
        text += f"\n{item}"
    return text


async def publishing_requested(
    db: AsyncSession,
    user: CurrentUser,
    course: Course,
    note: str | None,
    heading: str,
    lines: Collection[str],
) -> None:
    """``lines``: what publishing would change, under ``heading``."""
    text = f"Người gửi: {await _name_of(db, user)}."
    if note:
        text += f"\nGhi chú: {shorten(note, _MAX_NOTE)}"
    await notify(
        db,
        await _owners(db, course) - {user.user_id},
        NotificationType.PUBLISH_REQUESTED,
        f"Khóa {_course_name(course)} chờ bạn duyệt xuất bản",
        body=_with_list(text, heading, lines),
        link=_course_link(course),
    )


async def publishing_withdrawn(
    db: AsyncSession, user: CurrentUser, course: Course, request: CoursePublishRequest
) -> None:
    await notify(
        db,
        (await _owners(db, course) | {request.requested_by}) - {user.user_id},
        NotificationType.PUBLISH_WITHDRAWN,
        f"Yêu cầu duyệt nội dung khóa {_course_name(course)} đã được rút",
        body=f"Người rút: {await _name_of(db, user)}.",
        link=_course_link(course),
    )


async def publishing_approved(
    db: AsyncSession, user: CurrentUser, course: Course, request: CoursePublishRequest
) -> None:
    note = f"\nGhi chú: {request.decision_note}" if request.decision_note else ""
    await notify(
        db,
        {request.requested_by} - {user.user_id},
        NotificationType.PUBLISH_APPROVED,
        f"Khóa {_course_name(course)} đã được duyệt và xuất bản",
        body=f"Người duyệt: {await _name_of(db, user)}.{note}",
        link=_course_link(course),
    )


async def publishing_rejected(
    db: AsyncSession, user: CurrentUser, course: Course, request: CoursePublishRequest
) -> None:
    await notify(
        db,
        {request.requested_by} - {user.user_id},
        NotificationType.PUBLISH_REJECTED,
        f"Yêu cầu duyệt nội dung khóa {_course_name(course)} bị từ chối",
        body=f"Người từ chối: {await _name_of(db, user)}.\nLý do: {request.decision_note}",
        link=_course_link(course),
    )
