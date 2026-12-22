"""The questions of a bank (UC-19 steps 2 to 5, 2a, 5a and 5b), without the AI: a course's, or
the own bank of an exam without a course (common.question_banks).

Learners, quizzes and exams only ever get APPROVED questions, in their current version. Whoever
was already given a question keeps the version they had."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.bank import (
    Question,
    QuestionSource,
    QuestionStatus,
    QuestionTopic,
    QuestionType,
    QuestionUsage,
    QuestionVersion,
)
from xlearn_core.common.db.models.content import Topic
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.common.question_banks import Bank, check_bank, managed_questions
from xlearn_core.common.question_content import (
    QuestionContent,
    columns_of,
    content_of_version,
    problem_of,
)
from xlearn_core.common.question_uses import uses_of
from xlearn_core.modules.questions import repository
from xlearn_core.modules.questions.repository import QuestionFilter, Stats
from xlearn_core.modules.questions.schemas import (
    QuestionDetail,
    QuestionInput,
    QuestionPatch,
    QuestionRow,
    QuestionsPage,
    QuestionStatusCounts,
    QuestionVersionOut,
    TopicRef,
)
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError


def etag(updated_at: datetime) -> str:
    return f'"{updated_at.astimezone(UTC).isoformat()}"'


def _invalid(field: str, code: str) -> ProblemError:
    return ProblemError(
        400,
        "VALIDATION_FAILED",
        "Dữ liệu không hợp lệ",
        errors=[FieldError(field=field, code=code)],
    )


# ---------- Reading


async def list_questions(
    db: AsyncSession,
    user: CurrentUser,
    bank: Bank,
    flt: QuestionFilter,
    *,
    cursor: str | None,
    limit: int,
) -> QuestionsPage:
    await check_bank(db, user, bank)
    found = await repository.list_questions(
        db, bank, flt, cursor=Cursor.decode(cursor) if cursor else None, limit=limit + 1
    )
    rows, counts = found.rows[:limit], found.counts
    has_more = len(found.rows) > limit
    ids = [question.id for question, _ in rows]
    topics, stats = await repository.topics_of(db, ids), await repository.stats_of(db, ids)
    total = sum(counts.values())
    last = rows[-1][0] if has_more else None
    return QuestionsPage(
        items=[
            _row(question, version, topics.get(question.id, []), stats.get(question.id, Stats()))
            for question, version in rows
        ],
        page=PageInfo(
            next_cursor=Cursor(0, last.created_at, last.id).encode() if last else None,
            has_more=has_more,
        ),
        total_count=counts.get(flt.status, 0) if flt.status else total,
        counts=QuestionStatusCounts(
            all=total,
            draft=counts.get(QuestionStatus.DRAFT, 0),
            approved=counts.get(QuestionStatus.APPROVED, 0),
            rejected=counts.get(QuestionStatus.REJECTED, 0),
            retired=counts.get(QuestionStatus.RETIRED, 0),
        ),
    )


def _row(
    question: Question, version: QuestionVersion, topics: list[Topic], stats: Stats
) -> QuestionRow:
    return QuestionRow(
        id=question.id,
        type=question.type,
        status=question.status,
        source=question.source,
        usage=question.usage,
        difficulty=question.difficulty,
        stem=version.stem,
        topics=[TopicRef(id=topic.id, name=topic.name) for topic in topics],
        answer_count=stats.answers,
        correct_pct=stats.correct_pct,
        updated_at=question.updated_at,
    )


async def _detail(db: AsyncSession, question: Question) -> QuestionDetail:
    version = await repository.current_version(db, question)
    topics = await repository.topics_of(db, [question.id])
    stats = await repository.stats_of(db, [question.id])
    uses = await uses_of(db, question.course_id, [question.id])
    row = _row(question, version, topics.get(question.id, []), stats.get(question.id, Stats()))
    return QuestionDetail(
        **dict(row),
        course_id=question.course_id,
        exam_id=question.exam_id,
        content=content_of_version(version),
        version_no=version.version_no,
        uses=uses.get(question.id, []),
    )


async def _managed_question(
    db: AsyncSession, user: CurrentUser, question_id: uuid.UUID, *, lock: bool = False
) -> Question:
    query = select(Question).where(Question.id == question_id, managed_questions(user))
    if lock:
        # Attempts being given the question meanwhile only need its key.
        query = query.with_for_update(of=Question, key_share=True)
    question: Question | None = await db.scalar(query)
    if question is None or question.current_version_id is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy câu hỏi")
    return question


async def get_question(
    db: AsyncSession, user: CurrentUser, question_id: uuid.UUID
) -> QuestionDetail:
    return await _detail(db, await _managed_question(db, user, question_id))


async def list_versions(
    db: AsyncSession, user: CurrentUser, question_id: uuid.UUID
) -> list[QuestionVersionOut]:
    question = await _managed_question(db, user, question_id)
    return [
        QuestionVersionOut(
            id=version.id,
            version_no=version.version_no,
            content=content_of_version(version),
            created_by_name=name,
            created_at=version.created_at,
        )
        for version, name in await repository.list_versions(db, question.id)
    ]


# ---------- Writing


def usage_in(bank: Bank, usage: QuestionUsage) -> QuestionUsage:
    """An exam's own bank holds questions for exams only."""
    return QuestionUsage.EXAM if bank.exam_only else usage


def _check_content(qtype: QuestionType, content: QuestionContent) -> None:
    if code := problem_of(qtype, content):
        raise _invalid("content", code)


async def _set_topics(
    db: AsyncSession, question: Question, topic_ids: Collection[uuid.UUID]
) -> None:
    wanted = set(topic_ids)
    # Held, so that a topic being deleted is either gone here or found in use there.
    known = set(
        await db.scalars(
            select(Topic.id)
            .where(Topic.id.in_(wanted), Bank.of(question).has_topic())
            .with_for_update(read=True, key_share=True)
        )
    )
    if known != wanted:
        raise _invalid("topicIds", "NOT_FOUND")
    await db.execute(delete(QuestionTopic).where(QuestionTopic.question_id == question.id))
    db.add_all(QuestionTopic(question_id=question.id, topic_id=id_) for id_ in wanted)
    await db.flush()


async def _add_version(
    db: AsyncSession, user_id: uuid.UUID, question: Question, content: QuestionContent, no: int
) -> None:
    version = QuestionVersion(
        id=uuid7(),
        question_id=question.id,
        version_no=no,
        created_by=user_id,
        **columns_of(content),
    )
    db.add(version)
    await db.flush()
    question.current_version_id = version.id


async def add_question(
    db: AsyncSession,
    user_id: uuid.UUID,
    bank: Bank,
    data: QuestionInput,
    source: QuestionSource,
) -> Question:
    """The content has been checked. The caller commits."""
    question = Question(
        id=uuid7(),
        **bank.owner(),
        type=data.type,
        usage=usage_in(bank, data.usage),
        difficulty=data.difficulty,
        status=QuestionStatus.APPROVED if data.approve else QuestionStatus.DRAFT,
        source=source,
        created_by=user_id,
    )
    db.add(question)
    await db.flush()  # before the version, which points at it
    await _add_version(db, user_id, question, data.content, 1)
    await _set_topics(db, question, data.topic_ids)
    return question


async def _now(db: AsyncSession) -> datetime:
    now: datetime = (await db.scalars(select(func.clock_timestamp()))).one()
    return now


async def create_question(
    db: AsyncSession, user: CurrentUser, bank: Bank, data: QuestionInput
) -> QuestionDetail:
    await check_bank(db, user, bank)
    _check_content(data.type, data.content)
    question = await add_question(db, user.user_id, bank, data, QuestionSource.MANUAL)
    question.updated_at = await _now(db)
    await db.flush()
    view = await _detail(db, question)
    await db.commit()
    return view


async def update_question(
    db: AsyncSession, user: CurrentUser, question_id: uuid.UUID, patch: QuestionPatch, if_match: str
) -> QuestionDetail:
    question = await _managed_question(db, user, question_id, lock=True)
    if if_match.removeprefix("W/") != etag(question.updated_at):
        raise ProblemError(412, "PRECONDITION_FAILED", "Câu hỏi vừa được sửa ở nơi khác")
    if patch.usage is not None:
        question.usage = usage_in(Bank.of(question), patch.usage)
    if patch.difficulty is not None:
        question.difficulty = patch.difficulty
    if patch.topic_ids is not None:
        await _set_topics(db, question, patch.topic_ids)
    if patch.content is not None:
        version = await repository.current_version(db, question)
        if patch.content.model_dump() != content_of_version(version).model_dump():
            _check_content(question.type, patch.content)
            last = await repository.last_version_no(db, question.id)
            await _add_version(db, user.user_id, question, patch.content, last + 1)
    question.updated_at = await _now(db)
    await db.flush()
    view = await _detail(db, question)
    await db.commit()
    return view


async def set_status(
    db: AsyncSession, user: CurrentUser, question_id: uuid.UUID, status: QuestionStatus
) -> QuestionDetail:
    """Approving, retiring (5b, instead of deleting) and bringing back. Quizzes and videos skip
    a question that is not APPROVED; exams refuse to start without it."""
    question = await _managed_question(db, user, question_id, lock=True)
    if status != question.status:
        if status == QuestionStatus.APPROVED:
            version = await repository.current_version(db, question)
            if code := problem_of(question.type, content_of_version(version)):
                raise ProblemError(
                    409,
                    "QUESTION_INCOMPLETE",
                    "Câu hỏi chưa đủ để dùng",
                    errors=[FieldError(field="content", code=code)],
                )
        audit.record(
            db,
            user.user_id,
            "question.status",
            "question",
            question.id,
            before={"status": question.status.value},
            after={"status": status.value},
        )
        now = await _now(db)
        question.status = status
        question.retired_at = now if status == QuestionStatus.RETIRED else None
        question.updated_at = now
        await db.flush()
    view = await _detail(db, question)
    await db.commit()
    return view
