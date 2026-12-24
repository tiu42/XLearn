"""Copying a course into a new draft (UC-15 1b): its information, modules, lessons, topics,
quiz settings, in-video questions and, when asked, its approved questions. Learners,
assignments, exams and certificates stay behind.

Files (videos, slide images, covers) are shared with the source, not copied: a media asset
never changes once it is ready.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, and_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import attachments, draft_checkpoints, draft_quiz
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.bank import (
    Question,
    QuestionStatus,
    QuestionTopic,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import (
    CheckpointStatus,
    CompletionRule,
    ContentStatus,
    Course,
    CourseDepartment,
    CourseInstructor,
    CourseStatus,
    CourseTag,
    Lesson,
    LessonRevision,
    LessonType,
    Module,
    Quiz,
    QuizSlot,
    Resource,
    ResourceKind,
    Slide,
    SlideDeck,
    SlideDeckStatus,
    Topic,
    VideoCheckpoint,
)
from xlearn_core.common.draft_quiz import DraftSlot
from xlearn_core.common.managed_courses import visible_to
from xlearn_core.common.slide_decks import accepted, has_slides, newest_first
from xlearn_core.modules.courses.authoring import new_code, new_slug, save
from xlearn_core.modules.courses.authoring_repository import lock_names
from xlearn_core.modules.courses.authoring_schemas import AuthoringCourse, CourseDuplicateInput
from xlearn_shared.db_base import Base
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import ProblemError

type IdMap = dict[uuid.UUID, uuid.UUID]


def _copy[M: Base](row: M, **changes: Any) -> M:
    """A new row with the values of ``row``, except ``changes`` and its own timestamps."""
    columns = {c.key for c in row.__table__.columns} - {"created_at", "updated_at"}
    values = {c: value for c in columns if (value := getattr(row, c)) is not None}
    return type(row)(**(values | changes))


async def _all[M](db: AsyncSession, query: Select[M]) -> Sequence[M]:
    return (await db.scalars(query)).all()


async def duplicate_course(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: CourseDuplicateInput
) -> AuthoringCourse:
    """By a training manager, from any course they may see (22/12/2026): a course of another
    one makes a good starting point too."""
    await lock_names(db)  # before the row, in the same order everywhere
    source: Course | None = await db.scalar(
        select(Course).where(Course.id == course_id, visible_to(user)).with_for_update(of=Course)
    )
    if source is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy khóa học")
    course = _copy(
        source,
        id=uuid7(),
        slug=await new_slug(db, data.title),
        code=await new_code(db),
        title=data.title,
        status=CourseStatus.DRAFT,
        # Exams are not copied: a rule that needs one falls back to the lessons.
        completion_rule=CompletionRule.ALL_LESSONS,
        final_exam_id=None,
        duplicated_from_id=source.id,
        has_unpublished_changes=False,
        # What learners have is copied, not what waits to be published.
        draft_outline=None,
        draft_info=None,
        published_at=None,
        published_by=None,
        archived_at=None,
        created_by=user.user_id,
    )
    db.add(course)
    await db.flush()
    db.add(
        CourseInstructor(
            course_id=course.id, user_id=user.user_id, is_owner=True, assigned_by=user.user_id
        )
    )
    for tag in await _all(db, select(CourseTag).where(CourseTag.course_id == source.id)):
        db.add(_copy(tag, course_id=course.id))
    for department in await _all(
        db, select(CourseDepartment).where(CourseDepartment.course_id == source.id)
    ):
        db.add(_copy(department, course_id=course.id))

    topics = await _copy_topics(db, user, source, course)
    questions = (
        await _copy_questions(db, user, source, course, topics)
        if data.include_question_bank
        else {}
    )
    lessons = await _copy_lessons(db, user, source, course)
    await _copy_lesson_media(db, user, lessons)
    await attachments.copy(db, from_course=source.id, to_course=course.id)
    await _copy_quizzes(db, user, lessons, topics, questions)
    await _copy_checkpoints(db, user, lessons, questions, data.include_question_bank)
    await db.flush()
    await db.refresh(course)  # the defaults the database filled in
    return await save(db, user, course)


async def _copy_topics(
    db: AsyncSession, user: CurrentUser, source: Course, course: Course
) -> IdMap:
    ids: IdMap = {}
    for topic in await _all(db, select(Topic).where(Topic.course_id == source.id)):
        ids[topic.id] = uuid7()
        db.add(
            _copy(
                topic,
                id=ids[topic.id],
                course_id=course.id,
                copied_from_id=topic.id,
                created_by=user.user_id,
            )
        )
    await db.flush()
    return ids


async def _copy_questions(
    db: AsyncSession, user: CurrentUser, source: Course, course: Course, topics: IdMap
) -> IdMap:
    """The approved ones, in their current version only: they stay approved, as someone has
    already reviewed that text."""
    rows = (
        await db.execute(
            select(Question, QuestionVersion)
            .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
            .where(Question.course_id == source.id, Question.status == QuestionStatus.APPROVED)
            .order_by(Question.created_at, Question.id)
        )
    ).all()
    ids: IdMap = {}
    copies: list[tuple[Question, QuestionVersion]] = []
    for question, version in rows:
        ids[question.id] = uuid7()
        copies.append(
            (
                _copy(
                    question,
                    id=ids[question.id],
                    course_id=course.id,
                    current_version_id=None,
                    created_by=user.user_id,
                ),
                _copy(
                    version,
                    id=uuid7(),
                    question_id=ids[question.id],
                    version_no=1,
                    created_by=user.user_id,
                ),
            )
        )
    # Questions and versions point at each other.
    db.add_all(question for question, _ in copies)
    await db.flush()
    db.add_all(version for _, version in copies)
    await db.flush()
    for question, version in copies:
        question.current_version_id = version.id
    for link in await _all(db, select(QuestionTopic).where(QuestionTopic.question_id.in_(ids))):
        if link.topic_id in topics:
            db.add(QuestionTopic(question_id=ids[link.question_id], topic_id=topics[link.topic_id]))
    await db.flush()
    return ids


async def _copy_lessons(
    db: AsyncSession, user: CurrentUser, source: Course, course: Course
) -> IdMap:
    """Modules and lessons not archived, as drafts. The text is the published one, or the
    draft of a lesson never published."""
    modules: IdMap = {}
    for module in await _all(
        db,
        select(Module)
        .where(Module.course_id == source.id, Module.status != ContentStatus.ARCHIVED)
        .order_by(Module.position),
    ):
        modules[module.id] = uuid7()
        db.add(
            _copy(
                module,
                id=modules[module.id],
                course_id=course.id,
                copied_from_id=module.id,
                status=ContentStatus.DRAFT,
            )
        )
    await db.flush()

    originals = await _all(
        db,
        select(Lesson).where(
            Lesson.module_id.in_(modules), Lesson.status != ContentStatus.ARCHIVED
        ),
    )
    ids: IdMap = {lesson.id: uuid7() for lesson in originals}
    copies = {
        lesson.id: _copy(
            lesson,
            id=ids[lesson.id],
            module_id=modules[lesson.module_id],
            course_id=course.id,
            status=ContentStatus.DRAFT,
            prerequisite_lesson_id=None,
            published_revision_id=None,
            draft_revision_id=None,
            draft_checkpoints=None,  # _copy_checkpoints
            draft_quiz=None,  # _copy_quizzes
            draft_attachments=None,
        )
        for lesson in originals
    }
    with_video = set(
        await _all(
            db,
            select(Resource.lesson_id).where(
                Resource.lesson_id.in_(ids), Resource.kind == ResourceKind.MAIN_VIDEO
            ),
        )
    )
    for lesson in originals:
        # Like the text: what learners have, or the draft when they have nothing yet.
        if lesson.status == ContentStatus.PUBLISHED:
            copies[lesson.id].draft_allow_seek_forward = None
            if lesson.id in with_video:
                copies[lesson.id].draft_video_id = None
    db.add_all(copies.values())
    await db.flush()

    chosen = {
        revision_id: lesson.id
        for lesson in originals
        if (revision_id := lesson.published_revision_id or lesson.draft_revision_id)
    }
    revisions: IdMap = {}  # by original lesson
    for revision in await _all(db, select(LessonRevision).where(LessonRevision.id.in_(chosen))):
        lesson_id = chosen[revision.id]
        revisions[lesson_id] = uuid7()
        db.add(
            _copy(
                revision,
                id=revisions[lesson_id],
                lesson_id=ids[lesson_id],
                revision_no=1,
                created_by=user.user_id,
                published_at=None,
            )
        )
    await db.flush()
    for lesson in originals:
        copy = copies[lesson.id]
        copy.draft_revision_id = revisions.get(lesson.id)
        if lesson.prerequisite_lesson_id:  # an archived one is gone, and needs nothing
            copy.prerequisite_lesson_id = ids.get(lesson.prerequisite_lesson_id)
    await db.flush()
    return ids


async def _copy_lesson_media(db: AsyncSession, user: CurrentUser, lessons: IdMap) -> None:
    """Videos and attachments, and the slides learners see (or the newest of a lesson they do not
    have yet, once it has its pages)."""
    for resource in await _all(db, select(Resource).where(Resource.lesson_id.in_(lessons))):
        assert resource.lesson_id is not None  # chosen by its lesson
        db.add(_copy(resource, id=uuid7(), lesson_id=lessons[resource.lesson_id]))

    decks: IdMap = {}
    for deck in await _all(
        db,
        select(SlideDeck)
        .ext(distinct_on(SlideDeck.lesson_id))
        .join(Lesson, Lesson.id == SlideDeck.lesson_id)
        .where(
            SlideDeck.lesson_id.in_(lessons),
            SlideDeck.status != SlideDeckStatus.SUPERSEDED,
            has_slides,
        )
        .order_by(
            SlideDeck.lesson_id,
            and_(Lesson.status != ContentStatus.DRAFT, accepted).desc(),
            *newest_first,
        ),
    ):
        decks[deck.id] = uuid7()
        db.add(
            _copy(
                deck,
                id=decks[deck.id],
                lesson_id=lessons[deck.lesson_id],
                version=1,
                generation_job_id=None,
                created_by=user.user_id,
            )
        )
    await db.flush()
    for slide in await _all(db, select(Slide).where(Slide.deck_id.in_(decks))):
        db.add(_copy(slide, id=uuid7(), deck_id=decks[slide.deck_id]))


async def _copy_quizzes(
    db: AsyncSession, user: CurrentUser, lessons: IdMap, topics: IdMap, questions: IdMap
) -> None:
    """What learners have, or the draft of a quiz they do not have yet, like the video. Without
    its dates, which belong to the last run of the course. A fixed question goes away with its
    slot when it was not copied."""
    copies: dict[uuid.UUID, list[DraftSlot]] = {}
    for lesson in await _all(
        db, select(Lesson).where(Lesson.id.in_(lessons), Lesson.type == LessonType.QUIZ)
    ):
        quiz = (
            await draft_quiz.current(db, lesson)
            if lesson.status == ContentStatus.DRAFT
            else await draft_quiz.published(db, lesson.id)
        )
        if quiz is None:
            continue
        kept = [
            slot
            for slot in quiz.slots
            if (slot.question_id in questions if slot.question_id else slot.topic_id in topics)
        ]
        copies[lesson.id] = kept
        settings = {
            **quiz.settings.model_dump(),
            "opens_at": None,
            "closes_at": None,
            # Still within reach of the questions left.
            "pass_score": min(
                quiz.settings.pass_score, sum((slot.points for slot in kept), Decimal(0))
            ),
        }
        db.add(Quiz(lesson_id=lessons[lesson.id], updated_by=user.user_id, **settings))
    await db.flush()
    for lesson_id, kept in copies.items():
        for position, slot in enumerate(kept, start=1):
            db.add(
                QuizSlot(
                    id=uuid7(),
                    lesson_id=lessons[lesson_id],
                    position=position,
                    kind=slot.kind,
                    question_id=questions[slot.question_id] if slot.question_id else None,
                    topic_id=topics[slot.topic_id] if slot.topic_id else None,
                    points=slot.points,
                )
            )


async def _copy_checkpoints(
    db: AsyncSession,
    user: CurrentUser,
    lessons: IdMap,
    questions: IdMap,
    questions_too: bool,
) -> None:
    """Of the approved questions copied. What learners have, or the draft of a lesson they do
    not have yet, like the video."""
    drafts = {
        lesson.id: draft_checkpoints.load(lesson) or []
        for lesson in await _all(
            db,
            select(Lesson).where(
                Lesson.id.in_(lessons),
                Lesson.status == ContentStatus.DRAFT,
                Lesson.draft_checkpoints.is_not(None),
            ),
        )
    }
    for lesson_id, items in drafts.items():
        copy = await db.get_one(Lesson, lessons[lesson_id])
        copy.draft_checkpoints = draft_checkpoints.dump(
            [
                item.model_copy(
                    update={
                        "id": uuid7(),
                        "question_id": questions[item.question_id] if item.question_id else None,
                    }
                )
                for item in items
                # A question written in the draft goes with the bank it is meant for.
                if (item.question_id in questions if item.question_id else questions_too)
            ]
        )
    for checkpoint in await _all(
        db,
        select(VideoCheckpoint).where(
            VideoCheckpoint.lesson_id.in_(lessons.keys() - drafts.keys()),
            VideoCheckpoint.question_id.in_(questions),
            VideoCheckpoint.status == CheckpointStatus.ACTIVE,
        ),
    ):
        db.add(
            _copy(
                checkpoint,
                id=uuid7(),
                lesson_id=lessons[checkpoint.lesson_id],
                question_id=questions[checkpoint.question_id],
                created_by=user.user_id,
            )
        )
