from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser, CurrentUser, require_roles
from xlearn_core.common.db.session import get_session
from xlearn_core.common.notifications import NotificationSpace
from xlearn_core.modules.notifications import service
from xlearn_core.modules.notifications.schemas import (
    CourseMessageInput,
    CourseMessageResult,
    NotificationsPage,
)

router = APIRouter(tags=["Notifications"])
Db = Annotated[AsyncSession, Depends(get_session)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]


@router.get(
    "/me/notifications", operation_id="listMyNotifications", response_model=NotificationsPage
)
async def list_my_notifications(
    user: AuthenticatedUser,
    db: Db,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=service.MAX_LIMIT)] = 20,
    unread: bool = False,
    space: NotificationSpace | None = None,
) -> NotificationsPage:
    return await service.list_mine(
        db, user.user_id, cursor=cursor, limit=limit, unread=unread, space=space
    )


@router.post("/me/notifications/read-all", operation_id="markAllNotificationsRead", status_code=204)
async def mark_all_notifications_read(
    user: AuthenticatedUser, db: Db, space: NotificationSpace | None = None
) -> None:
    await service.mark_all_read(db, user.user_id, space=space)


@router.post(
    "/me/notifications/{notificationId}/read",
    operation_id="markNotificationRead",
    status_code=204,
)
async def mark_notification_read(
    user: AuthenticatedUser,
    db: Db,
    notification_id: Annotated[uuid.UUID, Path(alias="notificationId")],
) -> None:
    await service.mark_read(db, user.user_id, notification_id)


@router.post(
    "/courses/{courseId}/notifications",
    operation_id="sendCourseNotification",
    response_model=CourseMessageResult,
)
async def send_course_notification(
    user: Instructor,
    db: Db,
    course_id: Annotated[uuid.UUID, Path(alias="courseId")],
    data: CourseMessageInput,
) -> CourseMessageResult:
    return await service.send_course_message(db, user, course_id, data)
