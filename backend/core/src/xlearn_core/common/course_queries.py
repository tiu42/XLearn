"""SQL pieces shared by the course lists: catalog (Courses) and my courses (Learning)."""

from __future__ import annotations

import unicodedata
import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import Any

from sqlalchemy import ColumnElement, String, and_, case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import (
    ContentStatus,
    Course,
    CourseInstructor,
    CourseTag,
    Lesson,
    Module,
    Tag,
)
from xlearn_core.common.db.models.core import User


def _plain(value: ColumnElement[Any]) -> ColumnElement[str]:
    return func.unaccent(func.lower(value), type_=String)


class CourseSearch:
    """Accent-insensitive keyword search (4.8): every word must appear in the title,
    tags, description or instructor names. ``rank``: title 0, then tags 1, then the rest 2."""

    def __init__(self, q: str) -> None:
        words = unicodedata.normalize("NFC", q).split()
        tags = (
            select(func.string_agg(Tag.name, " "))
            .join(CourseTag, CourseTag.tag_id == Tag.id)
            .where(CourseTag.course_id == Course.id)
            .correlate(Course)
            .scalar_subquery()
        )
        instructors = (
            select(func.string_agg(User.full_name, " "))
            .join(CourseInstructor, CourseInstructor.user_id == User.id)
            .where(CourseInstructor.course_id == Course.id)
            .correlate(Course)
            .scalar_subquery()
        )
        title = _plain(func.concat_ws(" ", Course.title))
        title_tags = _plain(func.concat_ws(" ", Course.title, tags))
        everything = _plain(
            func.concat_ws(
                " ", Course.title, tags, Course.short_description, Course.description, instructors
            )
        )

        # strpos, not LIKE: % and _ typed by the user stay plain characters.
        def has_all_words(text: ColumnElement[str]) -> ColumnElement[bool]:
            return and_(*(func.strpos(text, _plain(literal(word, String))) > 0 for word in words))

        self.condition = has_all_words(everything)
        self.rank: ColumnElement[int] = case(
            (has_all_words(title), 0), (has_all_words(title_tags), 1), else_=2
        )


def clean_query(q: str | None) -> str | None:
    """None when there is nothing to search. PostgreSQL text cannot hold NUL."""
    return (q or "").replace("\x00", "").strip() or None


def visible_lesson() -> ColumnElement[bool]:
    """Lessons learners see: published, in a published module. Join Module first."""
    return and_(Lesson.status == ContentStatus.PUBLISHED, Module.status == ContentStatus.PUBLISHED)


async def count_lessons(
    db: AsyncSession, course_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    if not course_ids:
        return {}
    rows = await db.execute(
        select(Lesson.course_id, func.count())
        .join(Module, Module.id == Lesson.module_id)
        .where(Lesson.course_id.in_(course_ids), visible_lesson())
        .group_by(Lesson.course_id)
    )
    return {course_id: count for course_id, count in rows}


async def instructor_names(
    db: AsyncSession, course_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[str]]:
    """Names per course, the owner first."""
    names: dict[uuid.UUID, list[str]] = defaultdict(list)
    if not course_ids:
        return names
    rows = await db.execute(
        select(CourseInstructor.course_id, User.full_name)
        .join(User, User.id == CourseInstructor.user_id)
        .where(CourseInstructor.course_id.in_(course_ids))
        .order_by(CourseInstructor.is_owner.desc(), CourseInstructor.assigned_at, User.id)
    )
    for course_id, name in rows:
        names[course_id].append(name)
    return names
