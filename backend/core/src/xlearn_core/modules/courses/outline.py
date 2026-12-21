"""The chapters and lessons of a course (UC-16 steps 1, 2, 5 and 6a). What a lesson holds is
edited in the Lessons module (authoring.py).

Changes here have no draft: on a published course they reach learners at once, except new
lessons, which stay DRAFT until the next publishing (21/12/2026).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from sqlalchemy import exists, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    CheckpointStatus,
    ContentStatus,
    Course,
    CourseStatus,
    Lesson,
    LessonRevision,
    LessonType,
    MediaAsset,
    MediaStatus,
    Module,
    Quiz,
    QuizSlot,
    Resource,
    ResourceKind,
    Slide,
    SlideDeck,
    SlideDeckStatus,
    VideoCheckpoint,
)
from xlearn_core.common.db.models.learning import LessonProgress
from xlearn_core.common.lesson_completion import recount_course
from xlearn_core.common.managed_courses import (
    content_changed,
    has_unpublished_changes,
    lock_content,
    managed_course,
    managed_lesson,
)
from xlearn_core.modules.courses.outline_schemas import (
    ArchivedLesson,
    AuthoringModule,
    AuthoringOutline,
    AuthoringOutlineLesson,
    LessonContentState,
    LessonInput,
    ModuleInput,
    OutlineOrder,
)
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import ProblemError

# ---------- Reading


async def get_outline(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID
) -> AuthoringOutline:
    return await _view(db, await managed_course(db, user, course_id))


@dataclass(frozen=True)
class _Tree:
    modules: Sequence[Module]
    lessons: Sequence[Lesson]  # in course order

    def of(self, module_id: uuid.UUID) -> list[Lesson]:
        return [lesson for lesson in self.lessons if lesson.module_id == module_id]


async def _tree(db: AsyncSession, course_id: uuid.UUID) -> _Tree:
    """The chapters and lessons not archived, as they are in the database now."""
    fresh = {"populate_existing": True}
    modules = (
        await db.scalars(
            select(Module)
            .where(Module.course_id == course_id, Module.status != ContentStatus.ARCHIVED)
            .order_by(Module.position)
            .execution_options(**fresh)
        )
    ).all()
    lessons = (
        await db.scalars(
            select(Lesson)
            .join(Module, Module.id == Lesson.module_id)
            .where(
                Lesson.course_id == course_id,
                Lesson.status != ContentStatus.ARCHIVED,
                Module.status != ContentStatus.ARCHIVED,
            )
            .order_by(Module.position, Lesson.position)
            .execution_options(**fresh)
        )
    ).all()
    return _Tree(modules, lessons)


async def _view(db: AsyncSession, course: Course) -> AuthoringOutline:
    tree = await _tree(db, course.id)
    ids = [lesson.id for lesson in tree.lessons]
    with_text = set(
        await db.scalars(
            select(LessonRevision.lesson_id)
            .join(
                Lesson,
                LessonRevision.id
                == func.coalesce(Lesson.draft_revision_id, Lesson.published_revision_id),
            )
            .where(Lesson.id.in_(ids), func.btrim(LessonRevision.body_text, " \n") != "")
        )
    )
    videos = {
        lesson_id: status
        for lesson_id, status in await db.execute(
            select(Resource.lesson_id, MediaAsset.status)
            .join(MediaAsset, MediaAsset.id == Resource.media_asset_id)
            .where(Resource.lesson_id.in_(ids), Resource.kind == ResourceKind.MAIN_VIDEO)
        )
    }
    checkpoints = {
        lesson_id: count
        for lesson_id, count in await db.execute(
            select(VideoCheckpoint.lesson_id, func.count())
            .where(
                VideoCheckpoint.lesson_id.in_(ids),
                VideoCheckpoint.status == CheckpointStatus.ACTIVE,
            )
            .group_by(VideoCheckpoint.lesson_id)
        )
    }
    slides = {
        lesson_id: count
        for lesson_id, count in await db.execute(
            select(SlideDeck.lesson_id, func.count())
            .join(Slide, Slide.deck_id == SlideDeck.id)
            .where(SlideDeck.lesson_id.in_(ids), SlideDeck.status == SlideDeckStatus.ACCEPTED)
            .group_by(SlideDeck.lesson_id)
        )
    }
    slots = {
        lesson_id: count
        for lesson_id, count in await db.execute(
            select(QuizSlot.lesson_id, func.count())
            .where(QuizSlot.lesson_id.in_(ids))
            .group_by(QuizSlot.lesson_id)
        )
    }
    quizzes = {
        q.lesson_id: q for q in await db.scalars(select(Quiz).where(Quiz.lesson_id.in_(ids)))
    }
    changed = set(
        await db.scalars(select(Lesson.id).where(Lesson.id.in_(ids), has_unpublished_changes()))
    )
    studied = await _studied(db, ids)

    def state(lesson: Lesson) -> LessonContentState:
        match lesson.type:
            case LessonType.TEXT:
                ready = lesson.id in with_text
            case LessonType.SLIDES:
                ready = lesson.id in slides
            case LessonType.QUIZ:
                return (
                    LessonContentState.READY
                    if slots.get(lesson.id)
                    else LessonContentState.NO_QUESTIONS
                )
            case LessonType.VIDEO:
                video = videos.get(lesson.id)
                if video == MediaStatus.FAILED:
                    return LessonContentState.FAILED
                if video in (MediaStatus.UPLOADING, MediaStatus.PROCESSING):
                    return LessonContentState.PROCESSING
                ready = video == MediaStatus.READY
        return LessonContentState.READY if ready else LessonContentState.EMPTY

    def view(lesson: Lesson) -> AuthoringOutlineLesson:
        quiz = quizzes.get(lesson.id)
        counts = {LessonType.QUIZ: slots, LessonType.VIDEO: checkpoints}.get(lesson.type)
        return AuthoringOutlineLesson(
            id=lesson.id,
            title=lesson.title,
            type=lesson.type,
            status=lesson.status,
            is_required=lesson.is_required,
            estimated_minutes=lesson.estimated_minutes,
            prerequisite_lesson_id=(
                lesson.prerequisite_lesson_id if lesson.prerequisite_lesson_id in ids else None
            ),
            content_state=state(lesson),
            has_unpublished_changes=lesson.id in changed,
            question_count=None if counts is None else counts.get(lesson.id, 0),
            slide_count=slides.get(lesson.id, 0) if lesson.type == LessonType.SLIDES else None,
            time_limit_minutes=quiz.time_limit_minutes if quiz else None,
            max_attempts=quiz.max_attempts if quiz else None,
            has_learners=lesson.id in studied,
        )

    archived = await db.execute(
        select(Lesson, Module.title)
        .join(Module, Module.id == Lesson.module_id)
        .where(
            Lesson.course_id == course.id,
            Lesson.status == ContentStatus.ARCHIVED,
            Lesson.deleted_at.is_(None),
        )
        .order_by(Lesson.updated_at.desc(), Lesson.id)
    )
    return AuthoringOutline(
        course_id=course.id,
        course_title=course.title,
        course_status=course.status,
        modules=[
            AuthoringModule(
                id=module.id,
                title=module.title,
                is_default=module.is_default,
                lessons=[view(lesson) for lesson in tree.of(module.id)],
            )
            for module in tree.modules
        ],
        archived_lessons=[
            ArchivedLesson(id=lesson.id, title=lesson.title, type=lesson.type, module_title=title)
            for lesson, title in archived
        ],
    )


async def _studied(db: AsyncSession, lesson_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    """Lessons someone has opened: archived instead of deleted (6a)."""
    return set(
        await db.scalars(
            select(LessonProgress.lesson_id)
            .where(LessonProgress.lesson_id.in_(lesson_ids))
            .distinct()
        )
    )


# ---------- Order


async def _write_order(
    db: AsyncSession, course_id: uuid.UUID, order: dict[uuid.UUID, list[uuid.UUID]]
) -> None:
    """Numbers chapters and lessons from 1; archived ones keep out of the way after them.
    Leaves updated_at alone: a lesson open in the editor has not changed."""
    await db.flush()
    await db.execute(
        text(
            "SET CONSTRAINTS content.uq_modules_course_id_position,"
            " content.uq_lessons_module_id_position DEFERRED"
        )
    )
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


def _order_of(tree: _Tree) -> dict[uuid.UUID, list[uuid.UUID]]:
    return {module.id: [lesson.id for lesson in tree.of(module.id)] for module in tree.modules}


def _broken(order: list[uuid.UUID], needs: dict[uuid.UUID, uuid.UUID]) -> set[uuid.UUID]:
    """Lessons placed before the one that must be finished first."""
    at = {id_: i for i, id_ in enumerate(order)}
    return {id_ for id_, needed in needs.items() if needed in at and at[needed] > at[id_]}


async def reorder(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: OutlineOrder
) -> AuthoringOutline:
    course = await lock_content(db, user, course_id)
    tree = await _tree(db, course.id)
    lessons = {lesson.id: lesson for lesson in tree.lessons}
    order = {module.id: module.lesson_ids for module in data.modules}
    wanted = [id_ for module in data.modules for id_ in module.lesson_ids]
    if (
        len(order) != len(data.modules)
        or set(order) != {module.id for module in tree.modules}
        or len(wanted) != len(lessons)
        or set(wanted) != set(lessons)
    ):
        raise ProblemError(409, "OUTLINE_CHANGED", "Nội dung khóa vừa được sửa ở nơi khác")

    needs = {id_: n for id_, le in lessons.items() if (n := le.prerequisite_lesson_id)}
    # One that was already out of order (older data) does not block other moves.
    for id_ in _broken(wanted, needs) - _broken(list(lessons), needs):
        raise ProblemError(
            409,
            "PREREQUISITE_ORDER",
            "Bài điều kiện phải đứng trước",
            extensions={
                "lessonTitle": lessons[id_].title,
                "prerequisiteTitle": lessons[needs[id_]].title,
            },
        )

    # A published lesson moved to a new chapter must not vanish from learners' sight.
    for module in tree.modules:
        if module.status == ContentStatus.DRAFT and any(
            lessons[id_].status == ContentStatus.PUBLISHED and lessons[id_].module_id != module.id
            for id_ in order[module.id]
        ):
            module.status = ContentStatus.PUBLISHED
    await _write_order(db, course.id, order)
    return await _finish(db, course)


async def _finish(db: AsyncSession, course: Course) -> AuthoringOutline:
    await content_changed(db, course)
    view = await _view(db, course)
    await db.commit()
    return view


# ---------- Chapters


async def _managed_module(
    db: AsyncSession, user: CurrentUser, module_id: uuid.UUID
) -> tuple[Course, Module]:
    not_found = ProblemError(404, "NOT_FOUND", "Không tìm thấy chương")
    course_id = await db.scalar(select(Module.course_id).where(Module.id == module_id))
    if course_id is None:
        raise not_found
    course = await lock_content(db, user, course_id)
    module = await db.get_one(Module, module_id)
    if module.status == ContentStatus.ARCHIVED:
        raise not_found
    return course, module


async def create_module(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: ModuleInput
) -> AuthoringOutline:
    """At the end of the course."""
    course = await lock_content(db, user, course_id)
    order = _order_of(await _tree(db, course.id))
    module = Module(
        id=uuid7(),
        course_id=course.id,
        title=data.title,
        position=await _next_position(db, course.id),
        status=ContentStatus.DRAFT,
    )
    db.add(module)
    await _write_order(db, course.id, order | {module.id: []})
    return await _finish(db, course)


async def _next_position(db: AsyncSession, course_id: uuid.UUID) -> int:
    last = await db.scalar(select(func.max(Module.position)).where(Module.course_id == course_id))
    return (last or 0) + 1


async def rename_module(
    db: AsyncSession, user: CurrentUser, module_id: uuid.UUID, data: ModuleInput
) -> AuthoringOutline:
    course, module = await _managed_module(db, user, module_id)
    module.title = data.title
    module.is_default = False  # Q-19: a chapter the instructor named is one learners see
    return await _finish(db, course)


async def delete_module(
    db: AsyncSession, user: CurrentUser, module_id: uuid.UUID
) -> AuthoringOutline:
    """With its lessons, each deleted or archived. The chapter of an archived lesson is kept,
    archived too, for the lesson to come back to."""
    course, module = await _managed_module(db, user, module_id)
    tree = await _tree(db, course.id)
    await _remove(db, user, course, tree, tree.of(module.id))
    module.status = ContentStatus.ARCHIVED
    kept = await db.scalar(
        select(
            exists().where(
                Lesson.module_id == module.id,
                Lesson.status == ContentStatus.ARCHIVED,
                Lesson.deleted_at.is_(None),
            )
        )
    )
    now = await content_changed(db, course)
    if not kept:
        module.deleted_at, module.deleted_by = now, user.user_id
    audit.record(
        db, user.user_id, "module.delete", "module", module.id, before={"title": module.title}
    )
    await _write_order(db, course.id, _order_of(await _tree(db, course.id)))
    await recount_course(db, course, now)
    return await _finish(db, course)


# ---------- Lessons


async def create_lesson(
    db: AsyncSession, user: CurrentUser, module_id: uuid.UUID, data: LessonInput
) -> uuid.UUID:
    """A draft at the end of the chapter, required until told otherwise. Returns its id."""
    course, module = await _managed_module(db, user, module_id)
    last = await db.scalar(select(func.max(Lesson.position)).where(Lesson.module_id == module.id))
    order = _order_of(await _tree(db, course.id))
    lesson = Lesson(
        id=uuid7(),
        module_id=module.id,
        course_id=course.id,
        title=data.title,
        type=data.type,
        position=(last or 0) + 1,
        status=ContentStatus.DRAFT,
    )
    db.add(lesson)
    await db.flush()
    if data.type == LessonType.QUIZ:
        db.add(Quiz(lesson_id=lesson.id, updated_by=user.user_id))  # settings by default
    order[module.id].append(lesson.id)
    await _write_order(db, course.id, order)
    await content_changed(db, course)
    await db.commit()
    return lesson.id


async def _remove(
    db: AsyncSession, user: CurrentUser, course: Course, tree: _Tree, lessons: Sequence[Lesson]
) -> None:
    """UC-16 6a: archived when someone has opened it, else deleted. Lessons that needed it need
    nothing any more."""
    ids = {lesson.id for lesson in lessons}
    studied = await _studied(db, ids)
    now = await content_changed(db, course)
    for lesson in lessons:
        lesson.status = ContentStatus.ARCHIVED
        lesson.prerequisite_lesson_id = None
        lesson.updated_at = now
        if lesson.id not in studied:
            lesson.deleted_at, lesson.deleted_by = now, user.user_id
        audit.record(
            db,
            user.user_id,
            "lesson.archive" if lesson.id in studied else "lesson.delete",
            "lesson",
            lesson.id,
            before={"title": lesson.title},
        )
    for other in tree.lessons:
        if other.prerequisite_lesson_id in ids and other.id not in ids:
            other.prerequisite_lesson_id = None
            other.updated_at = now
    await db.flush()


async def delete_lesson(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID
) -> AuthoringOutline:
    course_id = (await managed_lesson(db, user, lesson_id)).course_id
    course = await lock_content(db, user, course_id)
    tree = await _tree(db, course.id)
    lesson = next((le for le in tree.lessons if le.id == lesson_id), None)
    if lesson is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy bài học")
    was_published = lesson.status == ContentStatus.PUBLISHED
    await _remove(db, user, course, tree, [lesson])
    await _write_order(db, course.id, _order_of(await _tree(db, course.id)))
    if was_published:
        await recount_course(db, course, lesson.updated_at)
    return await _finish(db, course)


async def restore_lesson(
    db: AsyncSession, user: CurrentUser, lesson_id: uuid.UUID
) -> AuthoringOutline:
    """An archived lesson goes back to the end of its chapter; an archived chapter comes back
    with it, at the end of the course. Learners see it again at once if they did before."""
    not_found = ProblemError(404, "NOT_FOUND", "Không tìm thấy bài học")
    course_id = await db.scalar(select(Lesson.course_id).where(Lesson.id == lesson_id))
    if course_id is None:
        raise not_found
    course = await lock_content(db, user, course_id)
    lesson = await db.scalar(
        select(Lesson).where(
            Lesson.id == lesson_id,
            Lesson.deleted_at.is_(None),
            Lesson.status == ContentStatus.ARCHIVED,
        )
    )
    if lesson is None:
        raise not_found
    order = _order_of(await _tree(db, course.id))
    seen = course.status != CourseStatus.DRAFT and (
        lesson.published_revision_id is not None or bool(await _studied(db, [lesson.id]))
    )
    status = ContentStatus.PUBLISHED if seen else ContentStatus.DRAFT
    lesson.status = status
    module = await db.get_one(Module, lesson.module_id)
    if seen or module.status == ContentStatus.ARCHIVED:
        module.status = status
    order.setdefault(module.id, []).append(lesson.id)
    now = await content_changed(db, course)
    lesson.updated_at = now
    audit.record(
        db, user.user_id, "lesson.restore", "lesson", lesson.id, after={"title": lesson.title}
    )
    await _write_order(db, course.id, order)
    if seen:
        await recount_course(db, course, now)
    return await _finish(db, course)
