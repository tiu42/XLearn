"""The topics of a course (UC-19 step 2): what its questions are about, and what quizzes and
exams draw random questions from."""

from __future__ import annotations

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import Course, Topic
from xlearn_core.common.managed_courses import lock_content, managed_by, managed_course
from xlearn_core.common.question_grading import normalize
from xlearn_core.modules.questions import repository
from xlearn_core.modules.questions.schemas import TopicInput, TopicOut
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import ProblemError


async def list_topics(db: AsyncSession, user: CurrentUser, course_id: uuid.UUID) -> list[TopicOut]:
    await managed_course(db, user, course_id)
    counts = await repository.count_by_topic(db, course_id)
    return [
        _view(topic, counts.get(topic.id, (0, 0)))
        for topic in await repository.list_topics(db, course_id)
    ]


def _view(topic: Topic, counts: tuple[int, int]) -> TopicOut:
    return TopicOut(
        id=topic.id, name=topic.name, question_count=counts[0], approved_count=counts[1]
    )


def _check_name(topics: list[Topic], name: str, own_id: uuid.UUID | None) -> None:
    """Told apart by more than case and accents, since importing finds them by name."""
    taken = {normalize(topic.name) for topic in topics if topic.id != own_id}
    if normalize(name) in taken:
        raise ProblemError(409, "TOPIC_NAME_TAKEN", "Khóa đã có topic này")


async def create_topic(
    db: AsyncSession, user: CurrentUser, course_id: uuid.UUID, data: TopicInput
) -> TopicOut:
    await lock_content(db, user, course_id)  # one name at a time
    topics = await repository.list_topics(db, course_id)
    _check_name(topics, data.name, None)
    topic = Topic(
        id=uuid7(),
        course_id=course_id,
        name=data.name,
        position=max((t.position for t in topics), default=0) + 1,
        created_by=user.user_id,
    )
    db.add(topic)
    await db.commit()
    return _view(topic, (0, 0))


async def _managed_topic(db: AsyncSession, user: CurrentUser, topic_id: uuid.UUID) -> Topic:
    """With its course held: quizzes are edited under the same lock."""
    topic: Topic | None = await db.scalar(
        select(Topic)
        .join(Course, Course.id == Topic.course_id)
        .where(Topic.id == topic_id, managed_by(user))
    )
    if topic is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy topic")
    await lock_content(db, user, topic.course_id)
    return topic


async def rename_topic(
    db: AsyncSession, user: CurrentUser, topic_id: uuid.UUID, data: TopicInput
) -> TopicOut:
    topic = await _managed_topic(db, user, topic_id)
    _check_name(await repository.list_topics(db, topic.course_id), data.name, topic.id)
    topic.name = data.name
    counts = await repository.count_by_topic(db, topic.course_id)
    view = _view(topic, counts.get(topic.id, (0, 0)))
    await db.commit()
    return view


async def delete_topic(db: AsyncSession, user: CurrentUser, topic_id: uuid.UUID) -> None:
    topic = await _managed_topic(db, user, topic_id)
    await db.refresh(topic, with_for_update=True)  # a question being given it waits, or is seen
    if await repository.topic_in_use(db, topic):
        raise ProblemError(
            409, "TOPIC_IN_USE", "Topic đang có câu hỏi hoặc đang được quiz, kỳ thi sử dụng"
        )
    # A course duplicated from this one keeps its own topic.
    await db.execute(
        update(Topic).where(Topic.copied_from_id == topic.id).values(copied_from_id=None)
    )
    await db.delete(topic)
    await db.commit()
