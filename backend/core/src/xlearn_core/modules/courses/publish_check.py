"""What must be put right before a course can be published (UC-15 6a), judged on the newest
content of the course and of each lesson: its draft where there is one. A lesson that may be left
out (not required) never blocks: it stays as learners have it, or out of their sight."""

from __future__ import annotations

import enum
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import draft_checkpoints, draft_info, draft_outline, draft_quiz, slide_decks
from xlearn_core.common.db.models.bank import Question
from xlearn_core.common.db.models.content import (
    CompletionRule,
    Course,
    Lesson,
    LessonRevision,
    LessonType,
    MediaAsset,
    MediaStatus,
    Slide,
    Topic,
)
from xlearn_core.common.db.models.exam import Exam, ExamStatus
from xlearn_core.common.draft_info import CourseInfo
from xlearn_core.common.lesson_video import draft_video, is_playable, published_video


class PublishIssueCode(enum.StrEnum):
    NO_REQUIRED_LESSON = "NO_REQUIRED_LESSON"
    FINAL_EXAM_MISSING = "FINAL_EXAM_MISSING"
    TEXT_EMPTY = "TEXT_EMPTY"
    VIDEO_MISSING = "VIDEO_MISSING"
    VIDEO_PROCESSING = "VIDEO_PROCESSING"
    VIDEO_FAILED = "VIDEO_FAILED"
    CHECKPOINT_OUT_OF_RANGE = "CHECKPOINT_OUT_OF_RANGE"
    CHECKPOINT_QUESTION_UNUSABLE = "CHECKPOINT_QUESTION_UNUSABLE"
    SLIDES_MISSING = "SLIDES_MISSING"
    SLIDES_PROCESSING = "SLIDES_PROCESSING"
    SLIDES_FAILED = "SLIDES_FAILED"
    QUIZ_NO_QUESTIONS = "QUIZ_NO_QUESTIONS"
    QUIZ_QUESTION_UNUSABLE = "QUIZ_QUESTION_UNUSABLE"
    QUIZ_TOPIC_SHORT = "QUIZ_TOPIC_SHORT"
    QUIZ_PASS_SCORE_TOO_HIGH = "QUIZ_PASS_SCORE_TOO_HIGH"


@dataclass(frozen=True)
class Issue:
    code: PublishIssueCode
    lesson: Lesson | None = None
    processing_pct: int | None = None
    topic_name: str | None = None
    needed: int | None = None
    available: int | None = None


@dataclass(frozen=True)
class Check:
    lessons: Sequence[Lesson]  # in course order, without those that go
    titles: dict[uuid.UUID, str]  # as they will be
    blocking: list[Issue]
    # Of lessons that are not required: they are not published this time.
    skipped: list[Issue]

    @property
    def ready(self) -> list[Lesson]:
        """The lessons that go to learners."""
        left_out = {issue.lesson.id for issue in self.skipped if issue.lesson}
        return [lesson for lesson in self.lessons if lesson.id not in left_out]


async def check(db: AsyncSession, course: Course) -> Check:
    items = draft_outline.lessons_of(await draft_outline.current(db, course))
    rows = {
        lesson.id: lesson
        for lesson in await db.scalars(
            select(Lesson)
            .where(Lesson.id.in_([item.id for item in items]))
            .execution_options(populate_existing=True)
        )
    }
    lessons = [rows[item.id] for item in items]
    required = {item.id for item in items if item.is_required}
    info = draft_info.current(course)
    blocking = []
    if not required:
        blocking.append(Issue(PublishIssueCode.NO_REQUIRED_LESSON))
    needs_exam = info.completion_rule != CompletionRule.ALL_LESSONS
    if needs_exam and not await _has_final_exam(db, course.id, info):
        blocking.append(Issue(PublishIssueCode.FINAL_EXAM_MISSING))
    skipped: list[Issue] = []
    for lesson in lessons:
        issues = await _lesson_issues(db, lesson)
        (blocking if lesson.id in required else skipped).extend(issues)
    return Check(lessons, {item.id: item.title for item in items}, blocking, skipped)


async def _has_final_exam(db: AsyncSession, course_id: uuid.UUID, info: CourseInfo) -> bool:
    exam = await db.get(Exam, info.final_exam_id) if info.final_exam_id else None
    return exam is not None and exam.course_id == course_id and exam.status != ExamStatus.ARCHIVED


async def _lesson_issues(db: AsyncSession, lesson: Lesson) -> list[Issue]:
    match lesson.type:
        case LessonType.TEXT:
            return await _text_issues(db, lesson)
        case LessonType.VIDEO:
            return await _video_issues(db, lesson)
        case LessonType.SLIDES:
            return await _slides_issues(db, lesson)
        case LessonType.QUIZ:
            return await _quiz_issues(db, lesson)


async def _text_issues(db: AsyncSession, lesson: Lesson) -> list[Issue]:
    revision_id = lesson.draft_revision_id or lesson.published_revision_id
    revision = await db.get(LessonRevision, revision_id) if revision_id else None
    if revision is None or not (revision.body_text or "").strip():
        return [Issue(PublishIssueCode.TEXT_EMPTY, lesson)]
    return []


async def _video_issues(db: AsyncSession, lesson: Lesson) -> list[Issue]:
    video = await draft_video(db, lesson) or await published_video(db, lesson.id)
    if video is None:
        return [Issue(PublishIssueCode.VIDEO_MISSING, lesson)]
    if video.status == MediaStatus.FAILED:
        return [Issue(PublishIssueCode.VIDEO_FAILED, lesson)]
    if not is_playable(video):
        return [
            Issue(PublishIssueCode.VIDEO_PROCESSING, lesson, processing_pct=video.processing_pct)
        ]
    items = await draft_checkpoints.current(db, lesson)
    issues = []
    if any(item.at_ms >= (video.duration_ms or 0) for item in items):
        issues.append(Issue(PublishIssueCode.CHECKPOINT_OUT_OF_RANGE, lesson))
    asked = {item.question_id for item in items if item.question_id}
    bank = await draft_checkpoints.bank_questions(db, lesson.course_id, asked)
    usable = {id_ for id_, (question, _) in bank.items() if draft_checkpoints.is_usable(question)}
    if asked - usable:
        issues.append(Issue(PublishIssueCode.CHECKPOINT_QUESTION_UNUSABLE, lesson))
    return issues


async def _slides_issues(db: AsyncSession, lesson: Lesson) -> list[Issue]:
    # A deck the AI wrote waits for someone to accept it: it is not published with the course.
    deck = await slide_decks.current_deck(db, lesson.id)
    if deck is None or not slide_decks.is_publishable(deck):
        return [Issue(PublishIssueCode.SLIDES_MISSING, lesson)]
    if await db.scalar(select(func.count()).where(Slide.deck_id == deck.id)):
        return []
    source = (
        await db.get(MediaAsset, deck.source_media_asset_id, populate_existing=True)
        if deck.source_media_asset_id
        else None
    )
    if source is None or source.status == MediaStatus.READY:
        return [Issue(PublishIssueCode.SLIDES_MISSING, lesson)]
    if source.status == MediaStatus.FAILED:
        return [Issue(PublishIssueCode.SLIDES_FAILED, lesson)]
    return [Issue(PublishIssueCode.SLIDES_PROCESSING, lesson, processing_pct=source.processing_pct)]


async def _quiz_issues(db: AsyncSession, lesson: Lesson) -> list[Issue]:
    quiz = await draft_quiz.current(db, lesson)
    if quiz is None or not quiz.slots:
        return [Issue(PublishIssueCode.QUIZ_NO_QUESTIONS, lesson)]
    issues = []
    if quiz.settings.pass_score > quiz.total_points:
        issues.append(Issue(PublishIssueCode.QUIZ_PASS_SCORE_TOO_HIGH, lesson))
    fixed = {slot.question_id for slot in quiz.slots if slot.question_id}
    # Once attempted its questions are locked: a retired one is left out of attempts (UC-08 2a).
    if fixed and not await draft_quiz.attempted(db, [lesson.id]):
        usable = await db.scalar(
            select(func.count()).where(Question.id.in_(fixed), draft_quiz.askable(lesson.course_id))
        )
        if usable != len(fixed):
            issues.append(Issue(PublishIssueCode.QUIZ_QUESTION_UNUSABLE, lesson))
    supply = await draft_quiz.topic_supply(db, lesson.course_id, quiz.slots)
    short = {id_: counts for id_, counts in supply.items() if counts[1] < counts[0]}
    names = await _topic_names(db, short)
    issues.extend(
        Issue(
            PublishIssueCode.QUIZ_TOPIC_SHORT,
            lesson,
            topic_name=names[topic_id],
            needed=needed,
            available=available,
        )
        for topic_id, (needed, available) in short.items()
    )
    return issues


async def _topic_names(db: AsyncSession, ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = await db.execute(select(Topic.id, Topic.name).where(Topic.id.in_(ids)))
    return {id_: name for id_, name in rows}
