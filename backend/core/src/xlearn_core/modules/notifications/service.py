"""Reading one's notifications, and "Gửi thông báo" to the learners of a course."""

from __future__ import annotations

import uuid

from sqlalchemy import ColumnElement, and_, func, literal, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import CourseStatus
from xlearn_core.common.db.models.core import User
from xlearn_core.common.db.models.learning import Enrollment, EnrollmentStatus
from xlearn_core.common.db.models.ops import Notification
from xlearn_core.common.due import today_in_vietnam
from xlearn_core.common.managed_courses import managed_course
from xlearn_core.common.notifications import (
    TEACHING_TYPES,
    NotificationSpace,
    NotificationType,
    notify,
)
from xlearn_core.common.pagination import Cursor, PageInfo, after
from xlearn_core.modules.notifications.schemas import (
    Audience,
    CourseMessageInput,
    CourseMessageResult,
    NotificationsPage,
    NotificationView,
)
from xlearn_shared.problem import ProblemError

MAX_LIMIT = 50


def _in_space(space: NotificationSpace | None) -> ColumnElement[bool]:
    """None: every space."""
    if space is None:
        return true()
    teaching = Notification.type.in_(TEACHING_TYPES)
    return teaching if space == NotificationSpace.TEACH else ~teaching


async def list_mine(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    cursor: str | None,
    limit: int,
    unread: bool,
    space: NotificationSpace | None,
) -> NotificationsPage:
    """Newest first; the unread ones are counted in the same space."""
    query = select(Notification).where(Notification.user_id == user_id, _in_space(space))
    if unread:
        query = query.where(Notification.read_at.is_(None))
    if cursor:
        query = query.where(
            after(
                Cursor.decode(cursor),
                literal(0),
                Notification.__table__.c.created_at,
                Notification.__table__.c.id,
            )
        )
    rows = list(
        await db.scalars(
            query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit + 1)
        )
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    unread_count = await db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None), _in_space(space))
    )
    last = rows[-1] if rows else None
    return NotificationsPage(
        items=[
            NotificationView(
                id=n.id,
                type=n.type,
                title=n.title,
                body=n.body,
                link=n.link,
                read_at=n.read_at,
                created_at=n.created_at,
            )
            for n in rows
        ],
        page=PageInfo(
            next_cursor=Cursor(0, last.created_at, last.id).encode() if has_more and last else None,
            has_more=has_more,
        ),
        unread_count=unread_count or 0,
    )


async def mark_read(db: AsyncSession, user_id: uuid.UUID, notification_id: uuid.UUID) -> None:
    """Reading it again keeps the first time."""
    found = await db.scalar(
        select(Notification.id).where(
            Notification.id == notification_id, Notification.user_id == user_id
        )
    )
    if found is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy thông báo")
    await db.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.read_at.is_(None))
        .values(read_at=func.now())
    )
    await db.commit()


async def mark_all_read(
    db: AsyncSession, user_id: uuid.UUID, *, space: NotificationSpace | None
) -> None:
    await db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None), _in_space(space))
        .values(read_at=func.now())
    )
    await db.commit()


async def send_course_message(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: CourseMessageInput
) -> CourseMessageResult:
    """ "Gửi thông báo" (Figma 339:*): to the learners of a published course the caller teaches."""
    course = await managed_course(db, user, course_id)
    if course.status != CourseStatus.PUBLISHED:
        raise ProblemError(422, "COURSE_NOT_PUBLISHED", "Khóa học chưa xuất bản, chưa có người học")
    who = {
        Audience.ALL: Enrollment.status.in_((EnrollmentStatus.ACTIVE, EnrollmentStatus.COMPLETED)),
        Audience.NOT_COMPLETED: Enrollment.status == EnrollmentStatus.ACTIVE,
        Audience.OVERDUE: and_(
            Enrollment.status == EnrollmentStatus.ACTIVE,
            Enrollment.due_date < today_in_vietnam(),
        ),
    }[data.audience]
    query = select(Enrollment.user_id).where(Enrollment.course_id == course.id, who)
    if data.department_id:
        query = query.join(User, User.id == Enrollment.user_id).where(
            User.department_id == data.department_id
        )
    learners = list(await db.scalars(query))
    sent = await notify(
        db,
        learners,
        NotificationType.COURSE_MESSAGE,
        data.title,
        body=data.body or None,
        link=f"/courses/{course.slug}",
    )
    audit.record(
        db,
        user.user_id,
        "course.notify",
        "course",
        course.id,
        after={
            "audience": str(data.audience),
            "departmentId": str(data.department_id) if data.department_id else None,
            "title": data.title,
            "sent": sent,
        },
    )
    await db.commit()
    return CourseMessageResult(sent=sent)
