"""The information of a course as its instructors edit it: name, code, descriptions, category,
level, length, cover, completion rule, final exam and attached files.

``courses.draft_info`` holds the fields that differ from what learners have, null when none does
(24/12/2026, UC-15 6b). Who may join and the certificate have no draft: only the owner decides
them, at once. A course never published has no draft either.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import attachments
from xlearn_core.common.attachments import AttachmentItem
from xlearn_core.common.db.models.content import (
    CompletionRule,
    Course,
    CourseLevel,
    CourseStatus,
)


class CourseInfo(BaseModel):
    title: str
    code: str
    short_description: str | None
    description: str | None
    category_id: uuid.UUID
    level: CourseLevel
    estimated_minutes: int | None
    completion_rule: CompletionRule
    final_exam_id: uuid.UUID | None
    cover_image_id: uuid.UUID | None


FIELDS = tuple(CourseInfo.model_fields)
_ATTACHMENTS = "attachments"


def published(course: Course) -> CourseInfo:
    return CourseInfo(**{name: getattr(course, name) for name in FIELDS})


def current(course: Course) -> CourseInfo:
    """The newest."""
    draft = {k: v for k, v in (course.draft_info or {}).items() if k != _ATTACHMENTS}
    return CourseInfo.model_validate(published(course).model_dump() | draft)


def draft_attachments(course: Course) -> list[AttachmentItem] | None:
    items = (course.draft_info or {}).get(_ATTACHMENTS)
    return None if items is None else attachments.load(items)


def changed_fields(course: Course) -> list[str]:
    """Names of what the next publishing changes."""
    return [name for name in (*FIELDS, _ATTACHMENTS) if name in (course.draft_info or {})]


def save(course: Course, info: CourseInfo) -> None:
    """Learners get it when the course is published, or at once if it never was."""
    if course.status == CourseStatus.DRAFT:
        for name in FIELDS:
            if getattr(course, name) != getattr(info, name):
                setattr(course, name, getattr(info, name))
        return
    live = published(course)
    new = info.model_dump(mode="json")
    draft = {name: new[name] for name in FIELDS if getattr(info, name) != getattr(live, name)}
    if course.draft_info and _ATTACHMENTS in course.draft_info:
        draft[_ATTACHMENTS] = course.draft_info[_ATTACHMENTS]
    course.draft_info = draft or None


def with_attachments(course: Course, items: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    """``draft_info`` with this list of files; None: those learners have."""
    draft = {k: v for k, v in (course.draft_info or {}).items() if k != _ATTACHMENTS}
    if items is not None:
        draft[_ATTACHMENTS] = items
    return draft or None


async def apply(db: AsyncSession, course: Course) -> list[str]:
    """When publishing. Returns the names of the fields that changed."""
    names = changed_fields(course)
    info, files = current(course), draft_attachments(course)
    for name in FIELDS:
        if name in names:
            setattr(course, name, getattr(info, name))
    if files is not None:
        await attachments.write(db, files, course_id=course.id)
    course.draft_info = None
    await db.flush()
    return names
