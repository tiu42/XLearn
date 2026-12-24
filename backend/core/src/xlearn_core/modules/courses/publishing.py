"""Publishing a course, for the first time or again (UC-15 step 6, 6a, 6b): everything its
instructors changed since the last time reaches learners, in one transaction.

Progress is kept. Only a video or a deck given another file starts over for who has not
finished it: the parts of the old one say nothing about the new one.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from pydantic.alias_generators import to_camel
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import (
    attachments,
    audit,
    draft_checkpoints,
    draft_info,
    draft_outline,
    slide_decks,
    teaching_notices,
)
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.bank import (
    Question,
    QuestionSource,
    QuestionStatus,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import (
    CheckpointStatus,
    ContentStatus,
    Course,
    CoursePublishRequest,
    CourseStatus,
    Lesson,
    LessonRevision,
    LessonType,
    Module,
    PublishRequestStatus,
    Resource,
    ResourceKind,
    SlideDeckStatus,
    VideoCheckpoint,
)
from xlearn_core.common.db.models.learning import Enrollment, LessonProgress, ProgressStatus
from xlearn_core.common.draft_checkpoints import CheckpointContent, DraftCheckpoint
from xlearn_core.common.lesson_completion import recount_course
from xlearn_core.common.managed_courses import (
    content_changed,
    lock_content,
    managed_course,
    not_owner,
    owns,
    pending_request,
)
from xlearn_core.common.question_content import QuestionContent, columns_of
from xlearn_core.modules.courses.authoring import view_of
from xlearn_core.modules.courses.authoring_schemas import AuthoringCourse
from xlearn_core.modules.courses.publish_changes import changes
from xlearn_core.modules.courses.publish_check import Check, Issue, check
from xlearn_core.modules.courses.publishing_schemas import PublishChange, PublishCheck, PublishIssue
from xlearn_core.modules.quizzes import publishing as quiz_publishing
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError


async def get_check(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> PublishCheck:
    course = await managed_course(db, user, course_id)
    result = await check(db, course)
    return PublishCheck(
        can_publish=not result.blocking,
        issues=[_issue(issue, result) for issue in result.blocking],
        skipped=[_issue(issue, result) for issue in result.skipped],
        changes=[
            PublishChange(
                kind=change.kind,
                title=change.title,
                lesson_id=change.lesson_id,
                previous_title=change.previous_title,
                module_title=change.module_title,
                previous_module_title=change.previous_module_title,
                fields=[to_camel(name) for name in change.fields],
                learner_count=change.learner_count,
            )
            for change in await changes(db, course, result)
        ],
    )


def _issue(issue: Issue, result: Check) -> PublishIssue:
    lesson = issue.lesson
    return PublishIssue(
        code=issue.code,
        lesson_id=lesson.id if lesson else None,
        lesson_title=result.titles[lesson.id] if lesson else None,
        lesson_type=lesson.type if lesson else None,
        processing_pct=issue.processing_pct,
        topic_name=issue.topic_name,
        needed=issue.needed,
        available=issue.available,
    )


def refuse_if_blocked(result: Check) -> None:
    """422 PUBLISH_CHECK_FAILED, one error per issue (UC-15 6a)."""
    if result.blocking:
        raise ProblemError(
            422,
            "PUBLISH_CHECK_FAILED",
            "Khóa học chưa đủ điều kiện xuất bản",
            errors=[
                FieldError(
                    field=f"lessons/{issue.lesson.id}" if issue.lesson else "course",
                    code=issue.code,
                )
                for issue in result.blocking
            ],
        )


async def publish_course(
    db: AsyncSession,
    user: CurrentUser,
    course_id: uuid.UUID,
    *,
    request_id: uuid.UUID | None = None,
    note: str | None = None,
) -> AuthoringCourse:
    """By the owner only (22/12/2026). A request to publish that waits is approved by it;
    ``request_id``: only if that one still waits (409 REQUEST_NOT_PENDING)."""
    course = await lock_content(db, user, course_id)
    if not await owns(db, user, course.id):
        raise not_owner()
    request = await pending_request(db, course.id)
    if request_id is not None and (request is None or request.id != request_id):
        raise ProblemError(409, "REQUEST_NOT_PENDING", "Yêu cầu này đã được xử lý")
    if course.status == CourseStatus.ARCHIVED:
        raise ProblemError(409, "COURSE_ARCHIVED", "Khóa học đang được lưu trữ")
    # Learners finish the request they are in, then wait. In id order, like every other writer
    # of progress.
    await db.execute(
        select(Enrollment.id)
        .where(Enrollment.course_id == course.id)
        .order_by(Enrollment.id)
        .with_for_update()
    )
    result = await check(db, course)
    refuse_if_blocked(result)

    now: datetime = (await db.scalars(select(func.clock_timestamp()))).one()
    before = course.status
    # Where everything is first: what goes is counted no more, and is not published.
    if (outline := draft_outline.draft_of(course)) is not None:
        await draft_outline.apply(db, user.user_id, course, outline)
    info_fields = await draft_info.apply(db, course)
    changed = [
        lesson for lesson in result.ready if await _publish_lesson(db, user.user_id, lesson, now)
    ]
    for module in await db.scalars(
        select(Module).where(Module.course_id == course.id, Module.status == ContentStatus.DRAFT)
    ):
        module.status = ContentStatus.PUBLISHED
    course.status = CourseStatus.PUBLISHED
    if course.published_at is None:
        # Kept from then on: the catalog lists the newest courses first.
        course.published_at = now
        course.published_by = user.user_id
    # By the application's clock, like the time results of exams were published, which it is
    # compared with: the database's may be a little behind.
    await recount_course(db, course, datetime.now(UTC))
    await content_changed(db, course)
    if request:
        request.status = PublishRequestStatus.APPROVED
        request.decided_by = user.user_id
        request.decided_at = now
        request.decision_note = note
        await teaching_notices.publishing_approved(db, user, course, request)
    _record(db, user, course, before, result, changed, info_fields, request)
    await db.flush()
    view = await view_of(db, user, course)
    await db.commit()
    return view


def _record(
    db: AsyncSession,
    user: CurrentUser,
    course: Course,
    before: CourseStatus,
    result: Check,
    changed: list[Lesson],
    info_fields: list[str],
    request: CoursePublishRequest | None,
) -> None:
    ready = {lesson.id for lesson in result.ready}
    audit.record(
        db,
        user.user_id,
        "course.publish",
        "course",
        course.id,
        before={"status": before},
        after={
            "status": course.status,
            "lessonIds": [str(lesson.id) for lesson in changed],
            "skippedLessonIds": [
                str(lesson.id) for lesson in result.lessons if lesson.id not in ready
            ],
            "infoFields": info_fields,
            "requestId": str(request.id) if request else None,
        },
    )


async def _publish_lesson(
    db: AsyncSession, user_id: uuid.UUID, lesson: Lesson, now: datetime
) -> bool:
    """True when learners get something new."""
    changed = lesson.status != ContentStatus.PUBLISHED
    lesson.status = ContentStatus.PUBLISHED
    match lesson.type:
        case LessonType.TEXT:
            changed |= await _publish_text(db, lesson, now)
        case LessonType.VIDEO:
            changed |= await _publish_video(db, lesson)
            changed |= await _publish_checkpoints(db, user_id, lesson, now)
        case LessonType.SLIDES:
            changed |= await _publish_slides(db, user_id, lesson, now)
        case LessonType.QUIZ:
            changed |= await quiz_publishing.publish(db, lesson, user_id, now)
    if lesson.draft_attachments is not None:
        await attachments.write(db, attachments.load(lesson.draft_attachments), lesson_id=lesson.id)
        lesson.draft_attachments = None
        changed = True
    if changed:
        # A form still open on the draft must not be saved over what it became (ETag).
        lesson.updated_at = now
    await db.flush()
    return changed


async def _publish_text(db: AsyncSession, lesson: Lesson, now: datetime) -> bool:
    draft_id = lesson.draft_revision_id
    lesson.draft_revision_id = None
    if draft_id is None or draft_id == lesson.published_revision_id:
        return False
    lesson.published_revision_id = draft_id
    revision = await db.get(LessonRevision, draft_id)
    assert revision is not None  # a foreign key
    revision.published_at = now
    return True


async def _publish_video(db: AsyncSession, lesson: Lesson) -> bool:
    changed = False
    if lesson.draft_allow_seek_forward is not None:
        lesson.allow_seek_forward = lesson.draft_allow_seek_forward
        lesson.draft_allow_seek_forward = None
        changed = True
    if lesson.draft_video_id is None:
        return changed
    resource = await db.scalar(
        select(Resource).where(
            Resource.lesson_id == lesson.id, Resource.kind == ResourceKind.MAIN_VIDEO
        )
    )
    if resource is None:
        db.add(
            Resource(
                id=uuid7(),
                lesson_id=lesson.id,
                kind=ResourceKind.MAIN_VIDEO,
                media_asset_id=lesson.draft_video_id,
            )
        )
    elif resource.media_asset_id != lesson.draft_video_id:
        resource.media_asset_id = lesson.draft_video_id
        await _start_over(db, lesson.id)
    lesson.draft_video_id = None
    return True


async def _start_over(db: AsyncSession, lesson_id: uuid.UUID) -> None:
    """For learners who have not finished the lesson, whose file is another one now."""
    await db.execute(
        update(LessonProgress)
        .where(
            LessonProgress.lesson_id == lesson_id,
            LessonProgress.status != ProgressStatus.COMPLETED,
        )
        .values(watched_ranges=None, watched_ms=0, max_position_ms=0, position_ms=None)
    )


async def _publish_slides(
    db: AsyncSession, user_id: uuid.UUID, lesson: Lesson, now: datetime
) -> bool:
    deck = await slide_decks.current_deck(db, lesson.id)
    if deck is None or not slide_decks.is_uploaded_draft(deck):
        return False
    old = await slide_decks.accepted_deck(db, lesson.id)
    if old is not None:
        old.status = SlideDeckStatus.SUPERSEDED
        await db.flush()  # before the new one: a lesson has at most one accepted deck
        await _start_over(db, lesson.id)
    deck.status = SlideDeckStatus.ACCEPTED
    deck.accepted_by = user_id
    deck.accepted_at = now
    return True


# ---------- In-video questions (common/draft_checkpoints.py)


async def _publish_checkpoints(
    db: AsyncSession, user_id: uuid.UUID, lesson: Lesson, now: datetime
) -> bool:
    items = draft_checkpoints.load(lesson)
    if items is None:
        return False
    rows = {
        row.id: row
        for row in await db.scalars(
            select(VideoCheckpoint).where(VideoCheckpoint.lesson_id == lesson.id)
        )
    }
    for item in items:
        question_id = await _publish_question(db, user_id, lesson.course_id, item, now)
        row = rows.pop(item.id, None)
        if row is None:
            row = VideoCheckpoint(id=item.id, lesson_id=lesson.id, created_by=user_id)
        row.question_id = question_id
        row.at_ms = item.at_ms
        row.show_explanation = item.show_explanation
        row.allow_skip = item.allow_skip
        row.status = CheckpointStatus.ACTIVE
        db.add(row)
    for row in rows.values():
        row.status = CheckpointStatus.REMOVED
    lesson.draft_checkpoints = None
    await db.flush()
    return True


async def _publish_question(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    item: DraftCheckpoint,
    now: datetime,
) -> uuid.UUID:
    """The question of the checkpoint, as the bank has it from now on."""
    if item.question_id is None:
        assert item.question is not None  # one or the other
        question = Question(
            id=uuid7(),
            course_id=course_id,
            type=item.question.type,
            usage=QuestionUsage.PRACTICE,
            status=QuestionStatus.APPROVED,
            source=QuestionSource.MANUAL,
            created_by=user_id,
        )
        db.add(question)
        await db.flush()  # before the version, which points at it
        await _add_version(db, user_id, question, item.question, 1)
        return question.id
    if item.question is None:
        return item.question_id
    question = (
        await db.scalars(
            select(Question)
            .where(Question.id == item.question_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()
    version = await db.get(QuestionVersion, question.current_version_id)
    assert version is not None  # the question is usable
    now_in_bank = draft_checkpoints.content_of(question, version)
    if now_in_bank.model_dump() != item.question.model_dump():
        last = await db.scalar(
            select(func.max(QuestionVersion.version_no)).where(
                QuestionVersion.question_id == question.id
            )
        )
        await _add_version(db, user_id, question, item.question, (last or 0) + 1)
        question.updated_at = now
    return question.id


async def _add_version(
    db: AsyncSession, user_id: uuid.UUID, question: Question, content: CheckpointContent, no: int
) -> None:
    columns = columns_of(
        QuestionContent(stem=content.stem, options=content.options, explanation=content.explanation)
    )
    version = QuestionVersion(
        id=uuid7(), question_id=question.id, version_no=no, created_by=user_id, **columns
    )
    db.add(version)
    await db.flush()
    question.current_version_id = version.id
