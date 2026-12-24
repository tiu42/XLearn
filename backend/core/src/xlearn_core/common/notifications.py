"""Writing notifications (7.x ops.notifications), in the transaction of what they are about.
Shared by every module that tells someone something, the Exams module included."""

from __future__ import annotations

import enum
import uuid
from collections.abc import Collection
from datetime import date

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import Course
from xlearn_core.common.db.models.ops import Notification
from xlearn_shared.ids import uuid7


class NotificationType(enum.StrEnum):
    COURSE_ASSIGNED = "COURSE_ASSIGNED"
    COURSE_DUE_SOON = "COURSE_DUE_SOON"
    COURSE_MESSAGE = "COURSE_MESSAGE"
    CERTIFICATE_ISSUED = "CERTIFICATE_ISSUED"
    CERTIFICATE_REVOKED = "CERTIFICATE_REVOKED"
    CERTIFICATE_RENEWED = "CERTIFICATE_RENEWED"
    # To who teaches (common/teaching_notices.py)
    COURSE_INSTRUCTOR_ADDED = "COURSE_INSTRUCTOR_ADDED"
    COURSE_OWNER_CHANGED = "COURSE_OWNER_CHANGED"
    EXAM_INSTRUCTOR_ADDED = "EXAM_INSTRUCTOR_ADDED"
    EXAM_OWNER_CHANGED = "EXAM_OWNER_CHANGED"
    PUBLISH_REQUESTED = "PUBLISH_REQUESTED"
    PUBLISH_WITHDRAWN = "PUBLISH_WITHDRAWN"
    PUBLISH_APPROVED = "PUBLISH_APPROVED"
    PUBLISH_REJECTED = "PUBLISH_REJECTED"


class NotificationSpace(enum.StrEnum):
    """Where a notification is read (24/12/2026); its type says which."""

    LEARN = "LEARN"
    TEACH = "TEACH"


# Every other type is for learners.
TEACHING_TYPES = (
    NotificationType.COURSE_INSTRUCTOR_ADDED,
    NotificationType.COURSE_OWNER_CHANGED,
    NotificationType.EXAM_INSTRUCTOR_ADDED,
    NotificationType.EXAM_OWNER_CHANGED,
    NotificationType.PUBLISH_REQUESTED,
    NotificationType.PUBLISH_WITHDRAWN,
    NotificationType.PUBLISH_APPROVED,
    NotificationType.PUBLISH_REJECTED,
)

MAX_TITLE = 200
MAX_BODY = 1000


def shorten(text: str, length: int) -> str:
    return text if len(text) <= length else text[: length - 1].rstrip() + "…"


async def notify(
    db: AsyncSession,
    user_ids: Collection[uuid.UUID],
    type_: NotificationType,
    title: str,
    *,
    body: str | None = None,
    link: str | None = None,
    dedupe_key: str | None = None,
) -> int:
    """One notification per user; with ``dedupe_key`` someone who already has one with that
    key gets no other. How many were written."""
    if not user_ids:
        return 0
    rows = [
        {
            "id": uuid7(),
            "user_id": user_id,
            "type": str(type_),
            "title": shorten(title, MAX_TITLE),
            "body": shorten(body, MAX_BODY) if body else None,
            "link": link,
            "dedupe_key": dedupe_key,
        }
        for user_id in dict.fromkeys(user_ids)
    ]
    statement = insert(Notification).values(rows)
    if dedupe_key is not None:
        statement = statement.on_conflict_do_nothing(
            index_elements=[Notification.user_id, Notification.dedupe_key],
            index_where=Notification.dedupe_key.is_not(None),
        )
    result = await db.execute(statement.returning(Notification.id))
    return len(result.all())


async def notify_assigned(
    db: AsyncSession, user_ids: Collection[uuid.UUID], course: Course, due: date | None
) -> int:
    """UC-15 step 7: the people a course was just assigned to."""
    return await notify(
        db,
        user_ids,
        NotificationType.COURSE_ASSIGNED,
        f"Bạn được chỉ định khóa “{course.title}”",
        body=f"Hạn hoàn thành: {due.strftime('%d/%m/%Y')}." if due else None,
        link=f"/courses/{course.slug}",
    )
