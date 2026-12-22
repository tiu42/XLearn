"""The chapters and lessons of a course (UC-16 steps 1, 2, 5 and 6a). What a lesson holds is
edited in the Lessons module (authoring.py).

The whole outline is saved at once, and a save has no draft: on a published course it reaches
learners at once, except new lessons, which stay DRAFT until the next publishing (21/12/2026).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import and_, func, select, text, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, draft_quiz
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
from xlearn_core.common.draft_quiz import QuizSettings
from xlearn_core.common.lesson_completion import recount_course
from xlearn_core.common.managed_courses import (
    content_changed,
    has_unpublished_changes,
    lock_for_editing,
    managed_course,
)
from xlearn_core.common.slide_decks import newest_first
from xlearn_core.modules.courses.outline_schemas import (
    ArchivedLesson,
    AuthoringModule,
    AuthoringOutline,
    AuthoringOutlineLesson,
    LessonContentState,
    OutlineInput,
)
from xlearn_shared.problem import FieldError, ProblemError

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
    archived = (
        await db.execute(
            select(Lesson, Module.title)
            .join(Module, Module.id == Lesson.module_id)
            .where(
                Lesson.course_id == course.id,
                Lesson.status == ContentStatus.ARCHIVED,
                Lesson.deleted_at.is_(None),
            )
            .order_by(Lesson.updated_at.desc(), Lesson.id)
            .execution_options(populate_existing=True)
        )
    ).all()
    live = {lesson.id for lesson in tree.lessons}
    ids = [*live, *(lesson.id for lesson, _ in archived)]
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
    # The status of the video, or of the file of slides that have no pages yet.
    files = {
        lesson_id: status
        for lesson_id, status in await db.execute(
            select(Lesson.id, MediaAsset.status)
            .outerjoin(
                Resource,
                and_(Resource.lesson_id == Lesson.id, Resource.kind == ResourceKind.MAIN_VIDEO),
            )
            .join(
                MediaAsset,
                MediaAsset.id == func.coalesce(Lesson.draft_video_id, Resource.media_asset_id),
            )
            .where(Lesson.id.in_(ids))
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
    checkpoints |= {
        lesson_id: count
        for lesson_id, count in await db.execute(
            select(Lesson.id, func.jsonb_array_length(Lesson.draft_checkpoints)).where(
                Lesson.id.in_(ids), Lesson.draft_checkpoints.is_not(None)
            )
        )
    }
    slides: dict[uuid.UUID, int] = {}
    for lesson_id, source, count in await db.execute(
        select(
            SlideDeck.lesson_id,
            MediaAsset.status,
            select(func.count()).where(Slide.deck_id == SlideDeck.id).scalar_subquery(),
        )
        .ext(distinct_on(SlideDeck.lesson_id))
        .outerjoin(MediaAsset, MediaAsset.id == SlideDeck.source_media_asset_id)
        .where(SlideDeck.lesson_id.in_(ids), SlideDeck.status != SlideDeckStatus.SUPERSEDED)
        .order_by(SlideDeck.lesson_id, *newest_first)
    ):
        slides[lesson_id] = count
        if not count and source is not None:
            files[lesson_id] = source
    slots = {
        lesson_id: count
        for lesson_id, count in await db.execute(
            select(QuizSlot.lesson_id, func.count())
            .where(QuizSlot.lesson_id.in_(ids))
            .group_by(QuizSlot.lesson_id)
        )
    }
    quizzes: dict[uuid.UUID, Quiz | QuizSettings] = {
        q.lesson_id: q for q in await db.scalars(select(Quiz).where(Quiz.lesson_id.in_(ids)))
    }
    attempted = await draft_quiz.attempted(db, quizzes)
    for lesson in [*tree.lessons, *(lesson for lesson, _ in archived)]:
        if draft := draft_quiz.load(lesson):
            quizzes[lesson.id] = draft.settings
            if lesson.id not in attempted:
                slots[lesson.id] = len(draft.slots)
    changed = set(
        await db.scalars(select(Lesson.id).where(Lesson.id.in_(ids), has_unpublished_changes()))
    )
    studied = await _studied(db, ids)

    def state(lesson: Lesson) -> LessonContentState:
        match lesson.type:
            case LessonType.TEXT:
                ready = lesson.id in with_text
            case LessonType.QUIZ:
                return (
                    LessonContentState.READY
                    if slots.get(lesson.id)
                    else LessonContentState.NO_QUESTIONS
                )
            case LessonType.VIDEO | LessonType.SLIDES:
                file = files.get(lesson.id)
                if file == MediaStatus.FAILED:
                    return LessonContentState.FAILED
                if file in (MediaStatus.UPLOADING, MediaStatus.PROCESSING):
                    return LessonContentState.PROCESSING
                ready = (
                    file == MediaStatus.READY
                    if lesson.type == LessonType.VIDEO
                    else bool(slides.get(lesson.id))
                )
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
                lesson.prerequisite_lesson_id if lesson.prerequisite_lesson_id in live else None
            ),
            content_state=state(lesson),
            has_unpublished_changes=lesson.id in changed,
            question_count=None if counts is None else counts.get(lesson.id, 0),
            slide_count=slides.get(lesson.id, 0) if lesson.type == LessonType.SLIDES else None,
            time_limit_minutes=quiz.time_limit_minutes if quiz else None,
            max_attempts=quiz.max_attempts if quiz else None,
            has_learners=lesson.id in studied,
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
            ArchivedLesson(**dict(view(lesson)), module_id=lesson.module_id, module_title=title)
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


async def _defer_positions(db: AsyncSession) -> None:
    """Two lessons may share a position until the end of the transaction."""
    await db.execute(
        text(
            "SET CONSTRAINTS content.uq_modules_course_id_position,"
            " content.uq_lessons_module_id_position DEFERRED"
        )
    )


async def _write_order(
    db: AsyncSession, course_id: uuid.UUID, order: dict[uuid.UUID, list[uuid.UUID]]
) -> None:
    """Numbers chapters and lessons from 1; archived ones keep out of the way after them.
    Leaves updated_at alone: a lesson open in the editor has not changed."""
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


# ---------- Saving


def etag(outline: AuthoringOutline) -> str:
    """Of what one save replaces: the chapters, their names and where each lesson is. Editing a
    lesson does not change it."""
    shape = [
        [[str(m.id), m.title, [str(le.id) for le in m.lessons]] for m in outline.modules],
        sorted(str(le.id) for le in outline.archived_lessons),
    ]
    return f'"{hashlib.sha256(json.dumps(shape).encode()).hexdigest()[:32]}"'


async def save_outline(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: OutlineInput, if_match: str
) -> AuthoringOutline:
    """The chapters and lessons as the instructor wants them, all of it or nothing (21/12/2026).
    What is not named goes (6a), what is not known is new, an archived lesson named comes back."""
    course = await lock_for_editing(db, user, course_id)
    before = await _view(db, course)
    if if_match.removeprefix("W/") != etag(before):
        raise ProblemError(412, "PRECONDITION_FAILED", "Nội dung khóa vừa được sửa ở nơi khác")

    tree = await _tree(db, course.id)
    order = {module.id: [lesson.id for lesson in module.lessons] for module in data.modules}
    wanted = [lesson.id for module in data.modules for lesson in module.lessons]
    if len(order) != len(data.modules) or len(set(wanted)) != len(wanted):
        raise _invalid("DUPLICATE_ID")

    await _defer_positions(db)
    removed = [lesson for lesson in tree.lessons if lesson.id not in set(wanted)]
    recount = any(lesson.status == ContentStatus.PUBLISHED for lesson in removed)
    if removed:
        await _remove(db, user, course, tree, removed)
    modules = await _put_modules(db, course, data)
    lessons = await _put_lessons(db, user, course, data)
    recount |= await _restore(db, user, course, modules, lessons)
    _check_prerequisites([lesson.id for lesson in tree.lessons], wanted, lessons)
    # A published lesson moved to a new chapter must not vanish from learners' sight.
    for id_, lesson_ids in order.items():
        if any(lessons[le].status == ContentStatus.PUBLISHED for le in lesson_ids):
            modules[id_].status = ContentStatus.PUBLISHED
    await _write_order(db, course.id, order)

    now = await content_changed(db, course)
    await _remove_modules(db, user, [m for m in tree.modules if m.id not in order], now)
    if recount:
        await recount_course(db, course, now)
    await db.flush()
    view = await _view(db, course)
    await db.commit()
    return view


def _invalid(code: str) -> ProblemError:
    return ProblemError(
        400,
        "VALIDATION_FAILED",
        "Dữ liệu không hợp lệ",
        errors=[FieldError(field="modules", code=code)],
    )


async def _put_modules(
    db: AsyncSession, course: Course, data: OutlineInput
) -> dict[uuid.UUID, Module]:
    """The chapters named, renamed or added; an archived one comes back with its lesson."""
    found = await db.scalars(select(Module).where(Module.id.in_([m.id for m in data.modules])))
    modules = {module.id: module for module in found}
    for wanted in data.modules:
        module = modules.get(wanted.id)
        if module is None:
            module = Module(
                id=wanted.id,
                course_id=course.id,
                title=wanted.title,
                position=1,  # until _write_order
                status=ContentStatus.DRAFT,
            )
            db.add(module)
            modules[module.id] = module
            continue
        if module.course_id != course.id or module.deleted_at is not None:
            raise _invalid("UNKNOWN_ID")
        if module.status == ContentStatus.ARCHIVED:
            module.status = ContentStatus.DRAFT
        if module.title != wanted.title:
            module.title = wanted.title
            module.is_default = False  # Q-19: a chapter the instructor named is one learners see
    await db.flush()
    return modules


async def _put_lessons(
    db: AsyncSession, user: CurrentUser, course: Course, data: OutlineInput
) -> dict[uuid.UUID, Lesson]:
    """The lessons named; new ones are drafts, required until told otherwise."""
    ids = [lesson.id for module in data.modules for lesson in module.lessons]
    lessons = {le.id: le for le in await db.scalars(select(Lesson).where(Lesson.id.in_(ids)))}
    for module in data.modules:
        for wanted in module.lessons:
            lesson = lessons.get(wanted.id)
            if lesson is not None:
                if lesson.course_id != course.id or lesson.deleted_at is not None:
                    raise _invalid("UNKNOWN_ID")
                continue
            if wanted.title is None or wanted.type is None:
                raise _invalid("UNKNOWN_ID")
            lesson = Lesson(
                id=wanted.id,
                module_id=module.id,
                course_id=course.id,
                title=wanted.title,
                type=wanted.type,
                position=1,  # until _write_order
                is_required=True,
                status=ContentStatus.DRAFT,
            )
            db.add(lesson)
            lessons[lesson.id] = lesson
            await db.flush()
            if wanted.type == LessonType.QUIZ:
                db.add(Quiz(lesson_id=lesson.id, updated_by=user.user_id))  # settings by default
    await db.flush()
    return lessons


async def _restore(
    db: AsyncSession,
    user: CurrentUser,
    course: Course,
    modules: dict[uuid.UUID, Module],
    lessons: dict[uuid.UUID, Lesson],
) -> bool:
    """Archived lessons named again. True when learners see one of them at once, as before."""
    archived = [le for le in lessons.values() if le.status == ContentStatus.ARCHIVED]
    if not archived:
        return False
    studied = await _studied(db, [lesson.id for lesson in archived])
    now = await content_changed(db, course)
    for lesson in archived:
        seen = course.status != CourseStatus.DRAFT and (
            lesson.published_revision_id is not None or lesson.id in studied
        )
        lesson.status = ContentStatus.PUBLISHED if seen else ContentStatus.DRAFT
        lesson.updated_at = now
        audit.record(
            db, user.user_id, "lesson.restore", "lesson", lesson.id, after={"title": lesson.title}
        )
    return any(lesson.status == ContentStatus.PUBLISHED for lesson in archived)


def _check_prerequisites(
    before: list[uuid.UUID], wanted: list[uuid.UUID], lessons: dict[uuid.UUID, Lesson]
) -> None:
    needs = {id_: n for id_ in wanted if (n := lessons[id_].prerequisite_lesson_id)}
    # One that was already out of order (older data) does not block other moves.
    for id_ in _broken(wanted, needs) - _broken(before, needs):
        raise ProblemError(
            409,
            "PREREQUISITE_ORDER",
            "Bài điều kiện phải đứng trước",
            extensions={
                "lessonTitle": lessons[id_].title,
                "prerequisiteTitle": lessons[needs[id_]].title,
            },
        )


def _broken(order: list[uuid.UUID], needs: dict[uuid.UUID, uuid.UUID]) -> set[uuid.UUID]:
    """Lessons placed before the one that must be finished first."""
    at = {id_: i for i, id_ in enumerate(order)}
    return {
        id_ for id_, needed in needs.items() if id_ in at and needed in at and at[needed] > at[id_]
    }


async def _remove_modules(
    db: AsyncSession, user: CurrentUser, modules: Sequence[Module], now: datetime
) -> None:
    """The chapter of an archived lesson is kept, archived too, for the lesson to come back to."""
    kept = set(
        await db.scalars(
            select(Lesson.module_id).where(
                Lesson.module_id.in_([module.id for module in modules]),
                Lesson.status == ContentStatus.ARCHIVED,
                Lesson.deleted_at.is_(None),
            )
        )
    )
    for module in modules:
        module.status = ContentStatus.ARCHIVED
        if module.id not in kept:
            module.deleted_at, module.deleted_by = now, user.user_id
        audit.record(
            db, user.user_id, "module.delete", "module", module.id, before={"title": module.title}
        )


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
