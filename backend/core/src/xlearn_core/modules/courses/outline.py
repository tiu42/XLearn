"""The chapters and lessons of a course (UC-16 steps 1, 2, 5 and 6a). What a lesson holds is
edited in the Lessons module (authoring.py).

The whole outline is saved at once. On a published course nothing of it reaches learners before
the next publishing (24/12/2026, common/draft_outline.py).
"""

from __future__ import annotations

import hashlib
import json
import uuid

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, draft_info, draft_outline, draft_quiz
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import (
    CheckpointStatus,
    ContentStatus,
    Course,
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
from xlearn_core.common.draft_outline import DraftLesson, DraftModule
from xlearn_core.common.draft_quiz import QuizSettings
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


async def _view(db: AsyncSession, course: Course) -> AuthoringOutline:
    outline = await draft_outline.current(db, course)
    placed = {lesson.id: lesson for lesson in draft_outline.lessons_of(outline)}
    rows = (
        await db.execute(
            select(Lesson, Module.title)
            .join(Module, Module.id == Lesson.module_id)
            .where(Lesson.course_id == course.id, Lesson.deleted_at.is_(None))
            .order_by(Lesson.updated_at.desc(), Lesson.id)
            .execution_options(populate_existing=True)
        )
    ).all()
    lessons = {lesson.id: lesson for lesson, _ in rows}
    # Archived, or taken away by the next publishing: these can come back.
    left_out = [
        (lesson, title)
        for lesson, title in rows
        if lesson.id not in placed and lesson.status != ContentStatus.DRAFT
    ]
    ids = [*placed, *(lesson.id for lesson, _ in left_out)]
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
    for lesson in (lessons[id_] for id_ in ids):
        if draft := draft_quiz.load(lesson):
            quizzes[lesson.id] = draft.settings
            if lesson.id not in attempted:
                slots[lesson.id] = len(draft.slots)
    changed = set(
        await db.scalars(select(Lesson.id).where(Lesson.id.in_(ids), has_unpublished_changes()))
    )
    studied = await draft_outline.studied(db, ids)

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
        item = placed.get(lesson.id) or draft_outline.of_lesson(lesson)
        quiz = quizzes.get(lesson.id)
        counts = {LessonType.QUIZ: slots, LessonType.VIDEO: checkpoints}.get(lesson.type)
        return AuthoringOutlineLesson(
            id=lesson.id,
            title=item.title,
            type=lesson.type,
            status=lesson.status,
            is_required=item.is_required,
            estimated_minutes=item.estimated_minutes,
            prerequisite_lesson_id=(
                item.prerequisite_lesson_id if item.prerequisite_lesson_id in placed else None
            ),
            content_state=state(lesson),
            has_unpublished_changes=lesson.id in changed
            or (lesson.id in placed and item != draft_outline.of_lesson(lesson)),
            question_count=None if counts is None else counts.get(lesson.id, 0),
            slide_count=slides.get(lesson.id, 0) if lesson.type == LessonType.SLIDES else None,
            time_limit_minutes=quiz.time_limit_minutes if quiz else None,
            max_attempts=quiz.max_attempts if quiz else None,
            has_learners=lesson.id in studied,
        )

    return AuthoringOutline(
        course_id=course.id,
        course_title=draft_info.current(course).title,
        course_status=course.status,
        modules=[
            AuthoringModule(
                id=module.id,
                title=module.title,
                is_default=module.is_default,
                lessons=[view(lessons[lesson.id]) for lesson in module.lessons],
            )
            for module in outline
        ],
        archived_lessons=[
            ArchivedLesson(**dict(view(lesson)), module_id=lesson.module_id, module_title=title)
            for lesson, title in left_out
        ],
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
    What is not named goes (6a), what is not known is new, an archived lesson named comes back.
    Learners of a published course see it with the next publishing (24/12/2026)."""
    course = await lock_for_editing(db, user, course_id)
    if if_match.removeprefix("W/") != etag(await _view(db, course)):
        raise ProblemError(412, "PRECONDITION_FAILED", "Nội dung khóa vừa được sửa ở nơi khác")

    before = await draft_outline.current(db, course)
    wanted = [lesson.id for module in data.modules for lesson in module.lessons]
    if len({m.id for m in data.modules}) != len(data.modules) or len(set(wanted)) != len(wanted):
        raise _invalid("DUPLICATE_ID")

    await draft_outline.defer_positions(db)
    modules = await _put_modules(db, course, data)
    lessons = await _put_lessons(db, user, course, data)
    await _restore(db, user, lessons)
    settings = {id_: draft_outline.of_lesson(row) for id_, row in lessons.items()}
    settings |= {le.id: le for le in draft_outline.lessons_of(before)}
    names = {module.id: module for module in before}
    outline = []
    for entry in data.modules:
        module = names.get(entry.id) or draft_outline.of_module(modules[entry.id], [])
        outline.append(
            DraftModule(
                id=entry.id,
                title=entry.title,
                # Q-19: a chapter the instructor named is one learners see.
                is_default=module.is_default and module.title == entry.title,
                lessons=[settings[lesson.id] for lesson in entry.lessons],
            )
        )
    _check_prerequisites([le.id for le in draft_outline.lessons_of(before)], wanted, settings)
    await draft_outline.save(db, user.user_id, course, outline)
    await content_changed(db, course)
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
    """The chapters named, new ones added; an archived one comes back with its lesson."""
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


async def _restore(db: AsyncSession, user: CurrentUser, lessons: dict[uuid.UUID, Lesson]) -> None:
    """Archived lessons named again: drafts until the next publishing, with the progress
    learners had."""
    for lesson in lessons.values():
        if lesson.status == ContentStatus.ARCHIVED:
            lesson.status = ContentStatus.DRAFT
            audit.record(
                db,
                user.user_id,
                "lesson.restore",
                "lesson",
                lesson.id,
                after={"title": lesson.title},
            )
    await db.flush()


def _check_prerequisites(
    before: list[uuid.UUID], wanted: list[uuid.UUID], lessons: dict[uuid.UUID, DraftLesson]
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
