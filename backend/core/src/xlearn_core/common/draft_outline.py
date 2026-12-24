"""The chapters and lessons of a course as its instructors edit them: order, names, and the
settings of each lesson (required, prerequisite, minutes). Shared by the Courses module (outline,
preview, publishing) and the Lessons module (the settings of one lesson).

``courses.draft_outline`` holds the whole tree while it differs from what learners have, null
otherwise (24/12/2026, UC-15 6b). Only what learners see waits: the rows of chapters and lessons
still DRAFT follow the tree at once, since nobody but the instructors sees them. A course never
published has no draft at all.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from datetime import datetime

from pydantic import BaseModel, ConfigDict, TypeAdapter
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit
from xlearn_core.common.db.models.content import (
    ContentStatus,
    Course,
    CourseStatus,
    Lesson,
    Module,
)
from xlearn_core.common.db.models.learning import LessonProgress


class DraftLesson(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: uuid.UUID
    title: str
    is_required: bool
    estimated_minutes: int | None
    prerequisite_lesson_id: uuid.UUID | None


class DraftModule(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: uuid.UUID
    title: str
    is_default: bool
    lessons: list[DraftLesson]


type Outline = list[DraftModule]

_OUTLINE = TypeAdapter(list[DraftModule])
_SETTINGS = ("title", "is_required", "estimated_minutes", "prerequisite_lesson_id")


def of_lesson(row: Lesson) -> DraftLesson:
    return DraftLesson(id=row.id, **{name: getattr(row, name) for name in _SETTINGS})


def of_module(row: Module, lessons: list[DraftLesson]) -> DraftModule:
    return DraftModule(id=row.id, title=row.title, is_default=row.is_default, lessons=lessons)


def lessons_of(outline: Outline) -> list[DraftLesson]:
    """In course order."""
    return [lesson for module in outline for lesson in module.lessons]


def without_missing(outline: Outline) -> Outline:
    """A lesson that needs one no longer in the course needs nothing."""
    ids = {lesson.id for lesson in lessons_of(outline)}
    return [
        module.model_copy(
            update={
                "lessons": [
                    lesson
                    if lesson.prerequisite_lesson_id is None or lesson.prerequisite_lesson_id in ids
                    else lesson.model_copy(update={"prerequisite_lesson_id": None})
                    for lesson in module.lessons
                ]
            }
        )
        for module in outline
    ]


# ---------- Reading


async def _rows(db: AsyncSession, course_id: uuid.UUID) -> tuple[Sequence[Module], list[Lesson]]:
    """Not archived, in course order, as they are in the database now."""
    await db.flush()
    modules = (
        await db.scalars(
            select(Module)
            .where(Module.course_id == course_id, Module.status != ContentStatus.ARCHIVED)
            .order_by(Module.position)
            .execution_options(populate_existing=True)
        )
    ).all()
    lessons = await db.scalars(
        select(Lesson)
        .join(Module, Module.id == Lesson.module_id)
        .where(
            Lesson.course_id == course_id,
            Lesson.status != ContentStatus.ARCHIVED,
            Module.status != ContentStatus.ARCHIVED,
        )
        .order_by(Module.position, Lesson.position)
        .execution_options(populate_existing=True)
    )
    return modules, list(lessons)


def _tree(modules: Iterable[Module], lessons: Collection[Lesson]) -> Outline:
    return without_missing(
        [of_module(m, [of_lesson(le) for le in lessons if le.module_id == m.id]) for m in modules]
    )


async def stored(db: AsyncSession, course_id: uuid.UUID) -> Outline:
    """As the rows have it: what learners see, and what is not published yet."""
    return _tree(*await _rows(db, course_id))


def draft_of(course: Course) -> Outline | None:
    if course.draft_outline is None:
        return None
    return _OUTLINE.validate_python(course.draft_outline)


async def current(db: AsyncSession, course: Course) -> Outline:
    """The newest tree."""
    draft = draft_of(course)
    return await stored(db, course.id) if draft is None else draft


async def place_of(db: AsyncSession, lesson: Lesson) -> tuple[uuid.UUID, DraftLesson] | None:
    """The chapter and the settings of a lesson not archived in the newest tree; None when the
    next publishing takes it away."""
    # The column alone: loading the course here would leave an old copy of it in the session.
    draft = await db.scalar(select(Course.draft_outline).where(Course.id == lesson.course_id))
    if draft is None:
        return lesson.module_id, of_lesson(lesson)
    for module in _OUTLINE.validate_python(draft):
        for item in module.lessons:
            if item.id == lesson.id:
                return module.id, item
    return None


async def studied(db: AsyncSession, lesson_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Lessons someone has opened, with how many people: archived instead of deleted (UC-16
    6a)."""
    rows = await db.execute(
        select(LessonProgress.lesson_id, func.count())
        .where(LessonProgress.lesson_id.in_(lesson_ids))
        .group_by(LessonProgress.lesson_id)
    )
    return {lesson_id: count for lesson_id, count in rows}


# ---------- Saving


async def defer_positions(db: AsyncSession) -> None:
    """Two lessons may share a position until the end of the transaction."""
    await db.execute(
        text(
            "SET CONSTRAINTS content.uq_modules_course_id_position,"
            " content.uq_lessons_module_id_position DEFERRED"
        )
    )


def seen(outline: Outline, published: Collection[uuid.UUID]) -> Outline:
    """What of it learners would see, given the lessons they have."""
    kept = [
        module.model_copy(update={"lessons": [le for le in module.lessons if le.id in published]})
        for module in outline
    ]
    return [module for module in kept if module.lessons]


async def save(db: AsyncSession, user_id: uuid.UUID, course: Course, wanted: Outline) -> None:
    """``wanted`` names chapters and lessons that exist and are not archived. Nothing is
    committed; the caller holds the course."""
    wanted = without_missing(wanted)
    modules, lessons = await _rows(db, course.id)
    published = {le.id for le in lessons if le.status == ContentStatus.PUBLISHED}
    if course.status == CourseStatus.DRAFT or seen(wanted, published) == seen(
        _tree(modules, lessons), published
    ):
        await apply(db, user_id, course, wanted)
        return

    # What learners do not see follows; the rest stays where it is.
    chapter = {le.id: module.id for module in wanted for le in module.lessons}
    settings = {le.id: le for le in lessons_of(wanted)}
    hidden = [le for le in lessons if le.id not in published]
    await _remove_lessons(db, user_id, [le for le in hidden if le.id not in settings])
    for lesson in hidden:
        if lesson.id in settings:
            _copy_settings(settings[lesson.id], lesson)
    order: dict[uuid.UUID, list[uuid.UUID]] = {
        module.id: [le.id for le in lessons if le.id in published and le.module_id == module.id]
        for module in modules
    }
    hidden_ids = {le.id for le in hidden}
    for id_, module_id in chapter.items():
        if id_ in hidden_ids:
            order[module_id].append(id_)
    names = {module.id: module for module in wanted}
    holds = {le.module_id for le in lessons if le.id in published}
    gone = [
        m
        for m in modules
        if m.status == ContentStatus.DRAFT and m.id not in names and m.id not in holds
    ]
    for module in modules:
        if module.status == ContentStatus.DRAFT and module.id in names:
            module.title = names[module.id].title
            module.is_default = names[module.id].is_default
    await _write_order(db, course.id, {k: v for k, v in order.items() if k not in _ids(gone)})
    await _remove_modules(db, user_id, gone)
    course.draft_outline = _OUTLINE.dump_python(wanted, mode="json")
    await db.flush()


async def apply(db: AsyncSession, user_id: uuid.UUID, course: Course, wanted: Outline) -> None:
    """Makes the rows what ``wanted`` says and drops the draft: when publishing, or at once when
    learners see no difference. Progress is not counted again here."""
    modules, lessons = await _rows(db, course.id)
    settings = {le.id: le for le in lessons_of(wanted)}
    await _remove_lessons(db, user_id, [le for le in lessons if le.id not in settings])
    kept = {le.id: le for le in lessons if le.id in settings}
    for id_, lesson in kept.items():
        _copy_settings(settings[id_], lesson)
    names = {module.id: module for module in wanted}
    for module in modules:
        if item := names.get(module.id):
            if (module.title, module.is_default) != (item.title, item.is_default):
                module.title, module.is_default = item.title, item.is_default
            # A published lesson moved to a new chapter must not vanish from learners' sight.
            if any(kept[le.id].status == ContentStatus.PUBLISHED for le in item.lessons):
                module.status = ContentStatus.PUBLISHED
    order = {module.id: [le.id for le in module.lessons] for module in wanted}
    await _write_order(db, course.id, order)
    await _remove_modules(db, user_id, [m for m in modules if m.id not in names])
    course.draft_outline = None
    await db.flush()


def _ids(modules: Iterable[Module]) -> set[uuid.UUID]:
    return {module.id for module in modules}


def _copy_settings(item: DraftLesson, row: Lesson) -> None:
    for name in _SETTINGS:
        if getattr(row, name) != getattr(item, name):
            setattr(row, name, getattr(item, name))


async def _now(db: AsyncSession) -> datetime:
    now: datetime = (await db.scalars(select(func.clock_timestamp()))).one()
    return now


async def _remove_lessons(
    db: AsyncSession, user_id: uuid.UUID, lessons: Collection[Lesson]
) -> None:
    """UC-16 6a: archived when someone has opened it, else deleted."""
    if not lessons:
        return
    opened = await studied(db, [lesson.id for lesson in lessons])
    now = await _now(db)
    for lesson in lessons:
        lesson.status = ContentStatus.ARCHIVED
        lesson.prerequisite_lesson_id = None
        lesson.updated_at = now
        if lesson.id not in opened:
            lesson.deleted_at, lesson.deleted_by = now, user_id
        audit.record(
            db,
            user_id,
            "lesson.archive" if lesson.id in opened else "lesson.delete",
            "lesson",
            lesson.id,
            before={"title": lesson.title},
        )


async def _remove_modules(
    db: AsyncSession, user_id: uuid.UUID, modules: Collection[Module]
) -> None:
    """The chapter of an archived lesson is kept, archived too, for the lesson to come back to."""
    if not modules:
        return
    await db.flush()
    kept = set(
        await db.scalars(
            select(Lesson.module_id).where(
                Lesson.module_id.in_(_ids(modules)),
                Lesson.status == ContentStatus.ARCHIVED,
                Lesson.deleted_at.is_(None),
            )
        )
    )
    now = await _now(db)
    for module in modules:
        module.status = ContentStatus.ARCHIVED
        if module.id not in kept:
            module.deleted_at, module.deleted_by = now, user_id
        audit.record(
            db, user_id, "module.delete", "module", module.id, before={"title": module.title}
        )


async def _write_order(
    db: AsyncSession, course_id: uuid.UUID, order: dict[uuid.UUID, list[uuid.UUID]]
) -> None:
    """Numbers chapters and lessons from 1; archived ones keep out of the way after them.
    Leaves updated_at alone: a lesson open in the editor has not changed."""
    await defer_positions(db)
    await db.flush()
    modules = (
        await db.execute(
            select(Module.id, Module.position)
            .where(Module.course_id == course_id)
            .order_by(Module.position)
        )
    ).all()
    lessons = (
        await db.execute(
            select(Lesson.id, Lesson.module_id, Lesson.position)
            .where(Lesson.course_id == course_id)
            .order_by(Lesson.position)
        )
    ).all()
    module_order = [*order, *(id_ for id_, _ in modules if id_ not in order)]
    was = {id_: position for id_, position in modules}
    for position, id_ in enumerate(module_order, 1):
        if was[id_] != position:
            await db.execute(
                update(Module)
                .where(Module.id == id_)
                .values(position=position, updated_at=Module.updated_at)
                .execution_options(synchronize_session=False)
            )

    placed = {id_ for ids in order.values() for id_ in ids}
    rest: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for id_, module_id, _ in lessons:
        if id_ not in placed:
            rest[module_id].append(id_)
    at = {id_: (module_id, position) for id_, module_id, position in lessons}
    for module_id in module_order:
        for position, id_ in enumerate([*order.get(module_id, []), *rest[module_id]], 1):
            if at[id_] != (module_id, position):
                await db.execute(
                    update(Lesson)
                    .where(Lesson.id == id_)
                    .values(module_id=module_id, position=position, updated_at=Lesson.updated_at)
                    .execution_options(synchronize_session=False)
                )
