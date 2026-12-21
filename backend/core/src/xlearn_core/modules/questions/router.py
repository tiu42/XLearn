"""Tag Question Bank: thin HTTP layer. Handler names match operationId."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.models.bank import (
    QuestionDifficulty,
    QuestionSource,
    QuestionStatus,
    QuestionType,
    QuestionUsage,
)
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.modules.questions import importing, service, topics
from xlearn_core.modules.questions.repository import QuestionFilter
from xlearn_core.modules.questions.schemas import (
    QuestionDetail,
    QuestionImportInput,
    QuestionImportResult,
    QuestionInput,
    QuestionPatch,
    QuestionsPage,
    QuestionStatusInput,
    QuestionVersionOut,
    TopicInput,
    TopicOut,
)

router = APIRouter(tags=["Question Bank"])

Db = Annotated[AsyncSession, Depends(get_session)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]
CourseId = Annotated[uuid.UUID, Path(alias="courseId")]
TopicId = Annotated[uuid.UUID, Path(alias="topicId")]
QuestionId = Annotated[uuid.UUID, Path(alias="questionId")]


@router.get("/courses/{courseId}/topics", operation_id="listTopics", response_model=list[TopicOut])
async def list_topics(user: Instructor, db: Db, course_id: CourseId) -> list[TopicOut]:
    return await topics.list_topics(db, user, course_id)


@router.post(
    "/courses/{courseId}/topics",
    operation_id="createTopic",
    response_model=TopicOut,
    status_code=201,
)
async def create_topic(user: Instructor, db: Db, course_id: CourseId, data: TopicInput) -> TopicOut:
    return await topics.create_topic(db, user, course_id, data)


@router.patch("/topics/{topicId}", operation_id="renameTopic", response_model=TopicOut)
async def rename_topic(user: Instructor, db: Db, topic_id: TopicId, data: TopicInput) -> TopicOut:
    return await topics.rename_topic(db, user, topic_id, data)


@router.delete("/topics/{topicId}", operation_id="deleteTopic", status_code=204)
async def delete_topic(user: Instructor, db: Db, topic_id: TopicId) -> None:
    await topics.delete_topic(db, user, topic_id)


@router.get(
    "/courses/{courseId}/questions", operation_id="listQuestions", response_model=QuestionsPage
)
async def list_questions(
    user: Instructor,
    db: Db,
    course_id: CourseId,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Annotated[str | None, Query(max_length=200)] = None,
    topic_id: Annotated[uuid.UUID | None, Query(alias="topicId")] = None,
    type: QuestionType | None = None,
    difficulty: QuestionDifficulty | None = None,
    status: QuestionStatus | None = None,
    source: QuestionSource | None = None,
    usage: QuestionUsage | None = None,
) -> QuestionsPage:
    flt = QuestionFilter(clean_query(q), topic_id, type, difficulty, status, source, usage)
    return await service.list_questions(db, user, course_id, flt, cursor=cursor, limit=limit)


def _tagged(response: Response, question: QuestionDetail) -> QuestionDetail:
    response.headers["ETag"] = service.etag(question.updated_at)
    return question


@router.post(
    "/courses/{courseId}/questions",
    operation_id="createQuestion",
    response_model=QuestionDetail,
    status_code=201,
)
async def create_question(
    user: Instructor, db: Db, response: Response, course_id: CourseId, data: QuestionInput
) -> QuestionDetail:
    return _tagged(response, await service.create_question(db, user, course_id, data))


@router.post(
    "/courses/{courseId}/question-imports",
    operation_id="importQuestions",
    response_model=QuestionImportResult,
)
async def import_questions(
    user: Instructor, db: Db, course_id: CourseId, data: QuestionImportInput
) -> QuestionImportResult:
    return await importing.import_questions(db, user, course_id, data, dry_run=False)


@router.post(
    "/courses/{courseId}/question-imports/preview",
    operation_id="previewQuestionImport",
    response_model=QuestionImportResult,
)
async def preview_question_import(
    user: Instructor, db: Db, course_id: CourseId, data: QuestionImportInput
) -> QuestionImportResult:
    return await importing.import_questions(db, user, course_id, data, dry_run=True)


@router.get("/questions/{questionId}", operation_id="getQuestion", response_model=QuestionDetail)
async def get_question(
    user: Instructor, db: Db, response: Response, question_id: QuestionId
) -> QuestionDetail:
    return _tagged(response, await service.get_question(db, user, question_id))


@router.patch(
    "/questions/{questionId}", operation_id="updateQuestion", response_model=QuestionDetail
)
async def update_question(
    user: Instructor,
    db: Db,
    response: Response,
    question_id: QuestionId,
    patch: QuestionPatch,
    if_match: Annotated[str, Header()],
) -> QuestionDetail:
    return _tagged(response, await service.update_question(db, user, question_id, patch, if_match))


@router.put(
    "/questions/{questionId}/status",
    operation_id="setQuestionStatus",
    response_model=QuestionDetail,
)
async def set_question_status(
    user: Instructor,
    db: Db,
    response: Response,
    question_id: QuestionId,
    data: QuestionStatusInput,
) -> QuestionDetail:
    return _tagged(response, await service.set_status(db, user, question_id, data.status))


@router.get(
    "/questions/{questionId}/versions",
    operation_id="listQuestionVersions",
    response_model=list[QuestionVersionOut],
)
async def list_question_versions(
    user: Instructor, db: Db, question_id: QuestionId
) -> list[QuestionVersionOut]:
    return await service.list_versions(db, user, question_id)
