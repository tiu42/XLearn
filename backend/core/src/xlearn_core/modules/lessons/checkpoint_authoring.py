"""Editing the in-video questions of a video lesson (UC-16 2b): the whole list is read and saved
with the lesson, as a draft (common/draft_checkpoints.py)."""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Collection

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.bank import (
    Question,
    QuestionStatus,
    QuestionTopic,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import (
    CheckpointStatus,
    ContentStatus,
    Lesson,
    QuizSlot,
    Topic,
    VideoCheckpoint,
)
from xlearn_core.common.db.models.exam import ExamQuestion
from xlearn_core.common.draft_checkpoints import (
    MAX_CHECKPOINTS,
    DraftCheckpoint,
    bank_questions,
    content_of,
    current,
    dump,
    is_usable,
    published,
)
from xlearn_core.common.lesson_video import draft_video, is_playable, published_video
from xlearn_core.common.managed_courses import managed_course
from xlearn_core.common.video_checkpoints import ASKED_TYPES, CheckpointMarker, CheckpointState
from xlearn_core.modules.lessons.authoring_schemas import (
    AuthoringCheckpoint,
    CheckpointQuestionChoice,
    CheckpointQuestionChoices,
    TopicOption,
)
from xlearn_core.modules.lessons.schemas import CheckpointQuestionPreview
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError

MIN_GAP_MS = 10_000
CHOICES = 50


def _invalid(code: str) -> ProblemError:
    return ProblemError(
        400,
        "VALIDATION_FAILED",
        "Dữ liệu không hợp lệ",
        errors=[FieldError(field="checkpoints", code=code)],
    )


async def view(db: AsyncSession, lesson: Lesson) -> list[AuthoringCheckpoint]:
    items = await current(db, lesson)
    ids = {item.question_id for item in items if item.question_id}
    bank = await bank_questions(db, lesson.course_id, ids)
    uses = await _uses_elsewhere(db, lesson.id, ids)
    result = []
    for item in items:
        asked = bank.get(item.question_id) if item.question_id else None
        content = item.question or (content_of(*asked) if asked else None)
        if content is None:
            continue
        result.append(
            AuthoringCheckpoint(
                id=item.id,
                at_ms=item.at_ms,
                show_explanation=item.show_explanation,
                allow_skip=item.allow_skip,
                question_id=item.question_id,
                question=content,
                is_edited=item.question is not None,
                is_usable=is_usable(asked[0]) if asked else item.question_id is None,
                other_uses=uses[item.question_id] if item.question_id else 0,
            )
        )
    return result


async def _uses_elsewhere(
    db: AsyncSession, lesson_id: uuid.UUID, ids: Collection[uuid.UUID]
) -> Counter[uuid.UUID]:
    """In how many other lessons and exams each question is: editing it changes them too."""
    uses: Counter[uuid.UUID] = Counter()
    if not ids:
        return uses
    for query in (
        select(QuizSlot.question_id, func.count(QuizSlot.lesson_id.distinct()))
        .join(Lesson, Lesson.id == QuizSlot.lesson_id)
        .where(QuizSlot.question_id.in_(ids), Lesson.status != ContentStatus.ARCHIVED)
        .group_by(QuizSlot.question_id),
        select(VideoCheckpoint.question_id, func.count(VideoCheckpoint.lesson_id.distinct()))
        .join(Lesson, Lesson.id == VideoCheckpoint.lesson_id)
        .where(
            VideoCheckpoint.question_id.in_(ids),
            VideoCheckpoint.lesson_id != lesson_id,
            VideoCheckpoint.status == CheckpointStatus.ACTIVE,
            Lesson.status != ContentStatus.ARCHIVED,
        )
        .group_by(VideoCheckpoint.question_id),
        select(ExamQuestion.question_id, func.count())
        .where(ExamQuestion.question_id.in_(ids))
        .group_by(ExamQuestion.question_id),
    ):
        for question_id, count in await db.execute(query):
            if question_id is not None:
                uses[question_id] += count
    return uses


async def save(db: AsyncSession, lesson: Lesson, sent: list[DraftCheckpoint]) -> None:
    """Replaces the list. Nothing is written to the bank or to what learners have."""
    items = sorted(sent, key=lambda item: item.at_ms)
    if len(items) > MAX_CHECKPOINTS:
        raise _invalid("TOO_MANY")
    if len({item.id for item in items}) < len(items):
        raise _invalid("DUPLICATE_ID")
    await _check_times(db, lesson, items)
    live = await published(db, lesson.id)
    items = await _check_questions(db, lesson, items)
    items = await _own_ids(db, lesson, items)
    lesson.draft_checkpoints = None if items == live else dump(items)


async def _check_times(db: AsyncSession, lesson: Lesson, items: list[DraftCheckpoint]) -> None:
    if not items:
        return
    video = await draft_video(db, lesson) or await published_video(db, lesson.id)
    if video is None or not is_playable(video):
        raise ProblemError(409, "VIDEO_NOT_READY", "Video chưa xử lý xong")
    if items[-1].at_ms >= (video.duration_ms or 0):
        raise ProblemError(422, "CHECKPOINT_OUT_OF_RANGE", "Mốc nằm ngoài độ dài video")
    if any(b.at_ms - a.at_ms < MIN_GAP_MS for a, b in zip(items, items[1:], strict=False)):
        raise ProblemError(422, "CHECKPOINT_TOO_CLOSE", "Hai mốc phải cách nhau ít nhất 10 giây")


async def _check_questions(
    db: AsyncSession, lesson: Lesson, items: list[DraftCheckpoint]
) -> list[DraftCheckpoint]:
    """Each question once, usable (or there already, though retired since), and its text only
    where it is not the one the bank has."""
    ids = [item.question_id for item in items if item.question_id]
    if len(set(ids)) < len(ids):
        raise ProblemError(422, "QUESTION_ALREADY_USED", "Câu hỏi đã dùng ở mốc khác của bài")
    bank = await bank_questions(db, lesson.course_id, ids)
    kept = {item.question_id for item in await current(db, lesson)}
    result = []
    for item in items:
        if item.question_id is not None:
            asked = bank.get(item.question_id)
            if asked is None or not (is_usable(asked[0]) or item.question_id in kept):
                raise ProblemError(422, "QUESTION_NOT_ELIGIBLE", "Câu hỏi không dùng được ở đây")
            if item.question is not None:
                if item.question.type != asked[0].type:
                    raise _invalid("QUESTION_TYPE_CHANGED")
                if item.question.model_dump() == content_of(*asked).model_dump():
                    item = item.model_copy(update={"question": None})
        result.append(item)
    return result


async def _own_ids(
    db: AsyncSession, lesson: Lesson, items: list[DraftCheckpoint]
) -> list[DraftCheckpoint]:
    """A checkpoint learners have that now asks another question becomes a new one: what they
    answered belongs to the old question, and the new one is still to be asked."""
    rows = await db.execute(
        select(VideoCheckpoint.id, VideoCheckpoint.lesson_id, VideoCheckpoint.question_id).where(
            VideoCheckpoint.id.in_([item.id for item in items])
        )
    )
    asked = {}
    for id_, lesson_id, question_id in rows:
        if lesson_id != lesson.id:
            raise _invalid("NOT_OF_THIS_LESSON")
        asked[id_] = question_id
    return [
        item.model_copy(update={"id": uuid7()})
        if item.id in asked and asked[item.id] != item.question_id
        else item
        for item in items
    ]


async def preview(
    db: AsyncSession, lesson: Lesson, duration_ms: int
) -> tuple[list[CheckpointMarker], list[CheckpointQuestionPreview]]:
    """The marks learners would see after publishing, and what is asked there."""
    items = [item for item in await view(db, lesson) if item.is_usable and item.at_ms < duration_ms]
    markers = [
        CheckpointMarker(
            id=item.id,
            at_ms=item.at_ms,
            state=CheckpointState.PENDING,
            allow_skip=item.allow_skip,
        )
        for item in items
    ]
    questions = [
        CheckpointQuestionPreview(
            checkpoint_id=item.id,
            show_explanation=item.show_explanation,
            question=item.question,
        )
        for item in items
    ]
    return markers, questions


async def list_questions(
    db: AsyncSession,
    user: CurrentUser,
    course_id: uuid.UUID,
    q: str | None,
    topic_id: uuid.UUID | None,
) -> CheckpointQuestionChoices:
    """The questions of the course a checkpoint may ask, newest first; the first ones only, as
    there is a search."""
    await managed_course(db, user, course_id)
    query = (
        select(Question, QuestionVersion)
        .join(QuestionVersion, QuestionVersion.id == Question.current_version_id)
        .where(
            Question.course_id == course_id,
            Question.status == QuestionStatus.APPROVED,
            Question.usage != QuestionUsage.EXAM,
            Question.type.in_(ASKED_TYPES),
        )
    )
    if q and q.strip():
        query = query.where(plain_search(q, QuestionVersion.stem))
    if topic_id:
        query = query.where(
            Question.id.in_(
                select(QuestionTopic.question_id).where(QuestionTopic.topic_id == topic_id)
            )
        )
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = await db.execute(
        query.order_by(Question.created_at.desc(), Question.id.desc()).limit(CHOICES)
    )
    items = [(question, content_of(question, version)) for question, version in rows]
    uses = await _uses_elsewhere(db, uuid.UUID(int=0), [question.id for question, _ in items])
    topics = await db.scalars(
        select(Topic).where(Topic.course_id == course_id).order_by(Topic.position, Topic.name)
    )
    return CheckpointQuestionChoices(
        items=[
            CheckpointQuestionChoice(
                question_id=question.id, question=content, uses=uses[question.id]
            )
            for question, content in items
        ],
        total_count=total or 0,
        topics=[TopicOption(id=topic.id, name=topic.name) for topic in topics],
    )
