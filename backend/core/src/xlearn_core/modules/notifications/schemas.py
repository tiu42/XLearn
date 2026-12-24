from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import ConfigDict, StringConstraints

from xlearn_core.common.pagination import PageInfo
from xlearn_core.common.schemas import ApiModel


class NotificationView(ApiModel):
    id: uuid.UUID
    type: str
    title: str
    body: str | None
    link: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationsPage(ApiModel):
    items: list[NotificationView]
    page: PageInfo
    unread_count: int


class Audience(enum.StrEnum):
    ALL = "ALL"  # ACTIVE and COMPLETED learners
    NOT_COMPLETED = "NOT_COMPLETED"
    OVERDUE = "OVERDUE"


class CourseMessageInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    body: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=1000)] = None
    audience: Audience = Audience.ALL
    # Only the people of this very department, not of those below it (a row of the report).
    department_id: uuid.UUID | None = None


class CourseMessageResult(ApiModel):
    sent: int
