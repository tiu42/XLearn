"""The topics of a bank (UC-19 step 2): what its questions are about, and what quizzes and
exams draw random questions from."""

from __future__ import annotations

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.content import Topic
from xlearn_core.common.question_banks import Bank, check_bank, managed_topics
from xlearn_core.common.question_grading import normalize
from xlearn_core.modules.questions import repository
from xlearn_core.modules.questions.schemas import TopicInput, TopicOut
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import ProblemError


async def list_topics(db: AsyncSession, user: CurrentUser, bank: Bank) -> list[TopicOut]:
    await check_bank(db, user, bank)
    counts = await repository.count_by_topic(db, bank)
    return [
        _view(topic, counts.get(topic.id, (0, 0)))
        for topic in await repository.list_topics(db, bank)
    ]


def _view(topic: Topic, counts: tuple[int, int]) -> TopicOut:
    return TopicOut(
        id=topic.id, name=topic.name, question_count=counts[0], approved_count=counts[1]
    )


def _check_name(topics: list[Topic], name: str, own_id: uuid.UUID | None) -> None:
    """Told apart by more than case and accents, since importing finds them by name."""
    taken = {normalize(topic.name) for topic in topics if topic.id != own_id}
    if normalize(name) in taken:
        raise ProblemError(409, "TOPIC_NAME_TAKEN", "Ngân hàng đã có topic này")


async def create_topic(
    db: AsyncSession, user: CurrentUser, bank: Bank, data: TopicInput
) -> TopicOut:
    await check_bank(db, user, bank, lock=True)  # one name at a time
    topics = await repository.list_topics(db, bank)
    _check_name(topics, data.name, None)
    topic = Topic(
        id=uuid7(),
        **bank.owner(),
        name=data.name,
        position=max((t.position for t in topics), default=0) + 1,
        created_by=user.user_id,
    )
    db.add(topic)
    await db.commit()
    return _view(topic, (0, 0))


async def _managed_topic(db: AsyncSession, user: CurrentUser, topic_id: uuid.UUID) -> Topic:
    """With its bank held: quizzes are edited under the same lock."""
    topic: Topic | None = await db.scalar(
        select(Topic).where(Topic.id == topic_id, managed_topics(user))
    )
    if topic is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy topic")
    await check_bank(db, user, Bank.of(topic), lock=True)
    return topic


async def rename_topic(
    db: AsyncSession, user: CurrentUser, topic_id: uuid.UUID, data: TopicInput
) -> TopicOut:
    topic = await _managed_topic(db, user, topic_id)
    _check_name(await repository.list_topics(db, Bank.of(topic)), data.name, topic.id)
    topic.name = data.name
    counts = await repository.count_by_topic(db, Bank.of(topic))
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
