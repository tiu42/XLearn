"""What publishing a course again would change for learners (24/12/2026): shown to the instructor
asking for it and to the owner deciding on it."""

from __future__ import annotations

import enum
import uuid
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import draft_info, draft_outline
from xlearn_core.common.db.models.content import ContentStatus, Course, CourseStatus, Lesson
from xlearn_core.common.draft_outline import DraftLesson
from xlearn_core.common.managed_courses import has_unpublished_changes
from xlearn_core.common.slide_decks import current_deck, is_uploaded_draft
from xlearn_core.modules.courses.publish_check import Check


class ChangeKind(enum.StrEnum):
    COURSE_INFO = "COURSE_INFO"
    MODULE_RENAMED = "MODULE_RENAMED"
    MODULE_MOVED = "MODULE_MOVED"
    LESSON_ADDED = "LESSON_ADDED"
    LESSON_REMOVED = "LESSON_REMOVED"
    LESSON_RENAMED = "LESSON_RENAMED"
    LESSON_MOVED = "LESSON_MOVED"
    LESSON_CONTENT = "LESSON_CONTENT"
    LESSON_SETTINGS = "LESSON_SETTINGS"


@dataclass(frozen=True)
class Change:
    kind: ChangeKind
    title: str  # of the course, chapter or lesson, as it will be
    lesson_id: uuid.UUID | None = None
    previous_title: str | None = None  # RENAMED
    module_title: str | None = None  # ADDED; MOVED to another chapter
    previous_module_title: str | None = None  # MOVED to another chapter
    fields: list[str] = field(default_factory=list)  # COURSE_INFO, LESSON_SETTINGS
    learner_count: int | None = None  # REMOVED: how many have opened it


_SETTINGS = ("is_required", "estimated_minutes", "prerequisite_lesson_id")


def moved[T](before: Sequence[T], after: Sequence[T]) -> set[T]:
    """The fewest of the items in both lists to move for one order to become the other: all but
    a longest run already in order."""
    at = {item: i for i, item in enumerate(before)}
    common = [item for item in after if item in at]
    ends: list[int] = []  # the smallest last position of a run of each length
    chain: list[int] = []  # the length of the longest run ending with each item
    for item in common:
        length = bisect_left(ends, at[item])
        ends[length : length + 1] = [at[item]]
        chain.append(length + 1)
    kept: set[T] = set()
    length = len(ends)
    for item, longest in zip(reversed(common), reversed(chain), strict=True):
        if longest == length:
            kept.add(item)
            length -= 1
    return set(common) - kept


async def changes(db: AsyncSession, course: Course, check: Check) -> list[Change]:
    """In the order: the course, its chapters, its lessons as they will be, then those that go.
    Optional lessons left out this time bring no new content."""
    if course.status == CourseStatus.DRAFT:
        return []
    found: list[Change] = []
    info = draft_info.current(course)
    if names := draft_info.changed_fields(course):
        found.append(Change(ChangeKind.COURSE_INFO, info.title, fields=names))

    stored = await draft_outline.stored(db, course.id)
    outline = await draft_outline.current(db, course)
    rows = {
        row.id: row
        for row in await db.scalars(
            select(Lesson).where(
                Lesson.course_id == course.id, Lesson.status != ContentStatus.ARCHIVED
            )
        )
    }
    published = {id_ for id_, row in rows.items() if row.status == ContentStatus.PUBLISHED}
    before = draft_outline.seen(stored, published)
    after = draft_outline.seen(outline, published)

    old_modules = {module.id: module for module in before}
    for module in after:
        old = old_modules.get(module.id)
        if old and old.title != module.title:
            found.append(Change(ChangeKind.MODULE_RENAMED, module.title, previous_title=old.title))
    shifted = moved([m.id for m in before], [m.id for m in after])
    found.extend(Change(ChangeKind.MODULE_MOVED, m.title) for m in after if m.id in shifted)

    old_lessons: dict[uuid.UUID, DraftLesson] = {}
    old_place = {}
    for module in before:
        for lesson in module.lessons:
            old_lessons[lesson.id], old_place[lesson.id] = lesson, module
    left = {module.id: [le.id for le in module.lessons] for module in before}
    ready = {lesson.id for lesson in check.ready}
    newer = set(
        await db.scalars(select(Lesson.id).where(Lesson.id.in_(rows), has_unpublished_changes()))
    )
    for module in outline:
        # Those of another chapter before are "moved" already.
        shifted = moved(left.get(module.id, []), [le.id for le in module.lessons])
        for lesson in module.lessons:
            was = old_lessons.get(lesson.id)
            if was is None:
                if lesson.id in ready:
                    found.append(
                        Change(
                            ChangeKind.LESSON_ADDED,
                            lesson.title,
                            lesson.id,
                            module_title=module.title,
                        )
                    )
                continue
            if was.title != lesson.title:
                found.append(
                    Change(
                        ChangeKind.LESSON_RENAMED,
                        lesson.title,
                        lesson.id,
                        previous_title=was.title,
                    )
                )
            place = old_place[lesson.id]
            if place.id != module.id:
                found.append(
                    Change(
                        ChangeKind.LESSON_MOVED,
                        lesson.title,
                        lesson.id,
                        module_title=module.title,
                        previous_module_title=place.title,
                    )
                )
            elif lesson.id in shifted:
                found.append(Change(ChangeKind.LESSON_MOVED, lesson.title, lesson.id))
            row = rows[lesson.id]
            settings = [n for n in _SETTINGS if getattr(was, n) != getattr(lesson, n)]
            if lesson.id in ready and lesson.id in newer:
                if row.draft_attachments is not None:
                    settings.append("attachments")
                if await _content_changed(db, row):
                    found.append(Change(ChangeKind.LESSON_CONTENT, lesson.title, lesson.id))
            if settings:
                found.append(
                    Change(ChangeKind.LESSON_SETTINGS, lesson.title, lesson.id, fields=settings)
                )

    kept = {lesson.id for lesson in draft_outline.lessons_of(outline)}
    gone = [lesson for id_, lesson in old_lessons.items() if id_ not in kept]
    opened = await draft_outline.studied(db, [lesson.id for lesson in gone])
    found.extend(
        Change(
            ChangeKind.LESSON_REMOVED,
            lesson.title,
            lesson.id,
            learner_count=opened.get(lesson.id, 0),
        )
        for lesson in gone
    )
    return found


async def _content_changed(db: AsyncSession, row: Lesson) -> bool:
    """Of a lesson with something newer: more than its attached files."""
    if row.draft_attachments is None:
        return True
    deck = await current_deck(db, row.id)
    return (
        (row.draft_revision_id not in (None, row.published_revision_id))
        or row.draft_video_id is not None
        or row.draft_allow_seek_forward is not None
        or row.draft_checkpoints is not None
        or row.draft_quiz is not None
        or (deck is not None and is_uploaded_draft(deck))
    )
