"""Tag Question Bank: thin HTTP layer. Handler names match operationId. A bank is reached as a
course's or as an exam's (common.question_banks)."""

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
from xlearn_core.common.question_banks import Bank, exam_bank
from xlearn_core.modules.questions import importing, service, topics
from xlearn_core.modules.questions.repository import QuestionFilter, QuestionPlace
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
ExamId = Annotated[uuid.UUID, Path(alias="examId")]
TopicId = Annotated[uuid.UUID, Path(alias="topicId")]
QuestionId = Annotated[uuid.UUID, Path(alias="questionId")]


# ---------- A bank, as a course's or an exam's: an exam of a course shares its course's.


async def _course_bank(course_id: CourseId) -> Bank:
    return Bank(course_id=course_id)


async def _exam_bank(user: Instructor, db: Db, exam_id: ExamId) -> Bank:
    return await exam_bank(db, user, exam_id)


CourseBank = Annotated[Bank, Depends(_course_bank)]
ExamBank = Annotated[Bank, Depends(_exam_bank)]


class QuestionQuery:
    def __init__(
        self,
        cursor: CursorParam = None,
        limit: LimitParam = DEFAULT_LIMIT,
        q: Annotated[str | None, Query(max_length=200)] = None,
        topic_id: Annotated[uuid.UUID | None, Query(alias="topicId")] = None,
        type: QuestionType | None = None,
        difficulty: QuestionDifficulty | None = None,
        status: QuestionStatus | None = None,
        source: QuestionSource | None = None,
        usage: QuestionUsage | None = None,
        usable_in: Annotated[QuestionPlace | None, Query(alias="usableIn")] = None,
        # As many as a quiz or an exam holds.
        exclude: Annotated[list[uuid.UUID] | None, Query(max_length=200)] = None,
    ) -> None:
        self.cursor, self.limit = cursor, limit
        self.filter = QuestionFilter(
            clean_query(q),
            topic_id,
            type,
            difficulty,
            status,
            source,
            usage,
            usable_in,
            exclude or (),
        )


Questions = Annotated[QuestionQuery, Depends()]


def _tagged(response: Response, question: QuestionDetail) -> QuestionDetail:
    response.headers["ETag"] = service.etag(question.updated_at)
    return question


@router.get("/courses/{courseId}/topics", operation_id="listTopics", response_model=list[TopicOut])
async def list_topics(user: Instructor, db: Db, bank: CourseBank) -> list[TopicOut]:
    return await topics.list_topics(db, user, bank)


@router.get(
    "/exams/{examId}/bank/topics", operation_id="listExamTopics", response_model=list[TopicOut]
)
async def list_exam_topics(user: Instructor, db: Db, bank: ExamBank) -> list[TopicOut]:
    return await topics.list_topics(db, user, bank)


@router.post(
    "/courses/{courseId}/topics",
    operation_id="createTopic",
    response_model=TopicOut,
    status_code=201,
)
async def create_topic(user: Instructor, db: Db, bank: CourseBank, data: TopicInput) -> TopicOut:
    return await topics.create_topic(db, user, bank, data)


@router.post(
    "/exams/{examId}/bank/topics",
    operation_id="createExamTopic",
    response_model=TopicOut,
    status_code=201,
)
async def create_exam_topic(user: Instructor, db: Db, bank: ExamBank, data: TopicInput) -> TopicOut:
    return await topics.create_topic(db, user, bank, data)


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
    user: Instructor, db: Db, bank: CourseBank, query: Questions
) -> QuestionsPage:
    return await service.list_questions(
        db, user, bank, query.filter, cursor=query.cursor, limit=query.limit
    )


@router.get(
    "/exams/{examId}/bank/questions", operation_id="listExamQuestions", response_model=QuestionsPage
)
async def list_exam_questions(
    user: Instructor, db: Db, bank: ExamBank, query: Questions
) -> QuestionsPage:
    return await service.list_questions(
        db, user, bank, query.filter, cursor=query.cursor, limit=query.limit
    )


@router.post(
    "/courses/{courseId}/questions",
    operation_id="createQuestion",
    response_model=QuestionDetail,
    status_code=201,
)
async def create_question(
    user: Instructor, db: Db, response: Response, bank: CourseBank, data: QuestionInput
) -> QuestionDetail:
    return _tagged(response, await service.create_question(db, user, bank, data))


@router.post(
    "/exams/{examId}/bank/questions",
    operation_id="createExamQuestion",
    response_model=QuestionDetail,
    status_code=201,
)
async def create_exam_question(
    user: Instructor, db: Db, response: Response, bank: ExamBank, data: QuestionInput
) -> QuestionDetail:
    return _tagged(response, await service.create_question(db, user, bank, data))


@router.post(
    "/courses/{courseId}/question-imports",
    operation_id="importQuestions",
    response_model=QuestionImportResult,
)
async def import_questions(
    user: Instructor, db: Db, bank: CourseBank, data: QuestionImportInput
) -> QuestionImportResult:
    return await importing.import_questions(db, user, bank, data, dry_run=False)


@router.post(
    "/exams/{examId}/bank/question-imports",
    operation_id="importExamQuestions",
    response_model=QuestionImportResult,
)
async def import_exam_questions(
    user: Instructor, db: Db, bank: ExamBank, data: QuestionImportInput
) -> QuestionImportResult:
    return await importing.import_questions(db, user, bank, data, dry_run=False)


@router.post(
    "/courses/{courseId}/question-imports/preview",
    operation_id="previewQuestionImport",
    response_model=QuestionImportResult,
)
async def preview_question_import(
    user: Instructor, db: Db, bank: CourseBank, data: QuestionImportInput
) -> QuestionImportResult:
    return await importing.import_questions(db, user, bank, data, dry_run=True)


@router.post(
    "/exams/{examId}/bank/question-imports/preview",
    operation_id="previewExamQuestionImport",
    response_model=QuestionImportResult,
)
async def preview_exam_question_import(
    user: Instructor, db: Db, bank: ExamBank, data: QuestionImportInput
) -> QuestionImportResult:
    return await importing.import_questions(db, user, bank, data, dry_run=True)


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
