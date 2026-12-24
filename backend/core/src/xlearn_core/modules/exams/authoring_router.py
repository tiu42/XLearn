"""Tag Exams, managing exams (UC-20): thin HTTP layer over authoring.py and grading.py. Admins
pass the role check and see every exam (2.1). Learners get none of this, the .seb file included.
Only a training manager creates an exam; what only its owner may do is checked by the services
(22/12/2026)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import course_covers
from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.session import get_session
from xlearn_core.common.instructors import InstructorsInput
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.common.redis import get_redis
from xlearn_core.modules.exams import authoring, grading, instructors, regrade, seb_config
from xlearn_core.modules.exams.authoring_repository import CandidateFilter, ExamFilter
from xlearn_core.modules.exams.authoring_schemas import (
    AuthoringExam,
    AuthoringExamsPage,
    AuthoringExamState,
    CandidateState,
    ExamAssigneesInput,
    ExamCandidateRow,
    ExamCandidatesPage,
    ExamInput,
    ExamOverrideInput,
    ExamPatch,
    ExamPeople,
    ExamQuestionsInput,
    ExamQuestionSources,
    GradeInput,
    GradingAttempt,
)
from xlearn_shared.problem import ProblemError

router = APIRouter(tags=["Exams"])

Db = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]
Manager = Annotated[CurrentUser, Depends(require_roles("TRAINING_MANAGER"))]
ExamId = Annotated[uuid.UUID, Path(alias="examId")]
AttemptId = Annotated[uuid.UUID, Path(alias="attemptId")]
IfMatch = Annotated[str, Header()]
Search = Annotated[str | None, Query(max_length=100)]


def _tagged(response: Response, exam: AuthoringExam) -> AuthoringExam:
    response.headers["ETag"] = authoring.etag(exam.updated_at)
    return exam


@router.get(
    "/authoring/exams", operation_id="listAuthoringExams", response_model=AuthoringExamsPage
)
async def list_authoring_exams(
    user: Instructor,
    db: Db,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Search = None,
    state: AuthoringExamState | None = None,
    course_id: Annotated[uuid.UUID | None, Query(alias="courseId")] = None,
) -> AuthoringExamsPage:
    flt = ExamFilter(q=clean_query(q), state=state, course_id=course_id)
    return await authoring.list_exams(db, user, flt, cursor=cursor, limit=limit)


@router.post("/exams", operation_id="createExam", response_model=AuthoringExam, status_code=201)
async def create_exam(
    user: Manager, db: Db, redis: RedisDep, response: Response, data: ExamInput
) -> AuthoringExam:
    return _tagged(response, await authoring.create_exam(db, redis, user, data))


@router.get(
    "/authoring/exams/{examId}", operation_id="getAuthoringExam", response_model=AuthoringExam
)
async def get_authoring_exam(
    user: Instructor, db: Db, response: Response, exam_id: ExamId
) -> AuthoringExam:
    return _tagged(response, await authoring.get_exam(db, user, exam_id))


@router.patch("/exams/{examId}", operation_id="updateExam", response_model=AuthoringExam)
async def update_exam(
    user: Instructor,
    db: Db,
    redis: RedisDep,
    response: Response,
    exam_id: ExamId,
    patch: ExamPatch,
    if_match: IfMatch,
) -> AuthoringExam:
    return _tagged(response, await authoring.update_exam(db, redis, user, exam_id, patch, if_match))


@router.put("/exams/{examId}/cover", operation_id="setExamCover", response_model=AuthoringExam)
async def set_exam_cover(
    user: Instructor,
    db: Db,
    redis: RedisDep,
    request: Request,
    response: Response,
    exam_id: ExamId,
) -> AuthoringExam:
    data = await course_covers.read_body(request)
    return _tagged(response, await authoring.set_cover(db, redis, user, exam_id, data))


@router.delete(
    "/exams/{examId}/cover", operation_id="removeExamCover", response_model=AuthoringExam
)
async def remove_exam_cover(
    user: Instructor, db: Db, redis: RedisDep, response: Response, exam_id: ExamId
) -> AuthoringExam:
    return _tagged(response, await authoring.remove_cover(db, redis, user, exam_id))


@router.delete("/exams/{examId}", operation_id="deleteExam", status_code=204)
async def delete_exam(user: Instructor, db: Db, exam_id: ExamId) -> None:
    await authoring.delete_exam(db, user, exam_id)


@router.get(
    "/exams/{examId}/question-sources",
    operation_id="listExamQuestionSources",
    response_model=ExamQuestionSources,
)
async def list_exam_question_sources(
    user: Instructor, db: Db, exam_id: ExamId
) -> ExamQuestionSources:
    return await authoring.question_sources(db, user, exam_id)


@router.put(
    "/exams/{examId}/questions", operation_id="setExamQuestions", response_model=AuthoringExam
)
async def set_exam_questions(
    user: Instructor,
    db: Db,
    redis: RedisDep,
    response: Response,
    exam_id: ExamId,
    data: ExamQuestionsInput,
    if_match: IfMatch,
) -> AuthoringExam:
    return _tagged(
        response, await authoring.set_questions(db, redis, user, exam_id, data, if_match)
    )


@router.get("/exam-candidates/search", operation_id="searchExamPeople", response_model=ExamPeople)
async def search_exam_people(user: Instructor, db: Db, q: Search = None) -> ExamPeople:
    return await authoring.search_people(db, clean_query(q))


@router.put(
    "/exams/{examId}/assignees", operation_id="setExamAssignees", response_model=AuthoringExam
)
async def set_exam_assignees(
    user: Instructor,
    db: Db,
    redis: RedisDep,
    response: Response,
    exam_id: ExamId,
    data: ExamAssigneesInput,
    if_match: IfMatch,
) -> AuthoringExam:
    return _tagged(
        response, await authoring.set_assignees(db, redis, user, exam_id, data, if_match)
    )


@router.put(
    "/exams/{examId}/instructors", operation_id="setExamInstructors", response_model=AuthoringExam
)
async def set_exam_instructors(
    user: Instructor,
    db: Db,
    redis: RedisDep,
    response: Response,
    exam_id: ExamId,
    data: InstructorsInput,
    if_match: IfMatch,
) -> AuthoringExam:
    exam = await instructors.set_instructors(db, redis, user, exam_id, data, if_match)
    return _tagged(response, exam)


@router.post("/exams/{examId}/publish", operation_id="publishExam", response_model=AuthoringExam)
async def publish_exam(
    user: Instructor, db: Db, redis: RedisDep, response: Response, exam_id: ExamId
) -> AuthoringExam:
    return _tagged(response, await authoring.publish_exam(db, redis, user, exam_id))


@router.post("/exams/{examId}/open", operation_id="openExam", response_model=AuthoringExam)
async def open_exam(
    user: Instructor, db: Db, redis: RedisDep, response: Response, exam_id: ExamId
) -> AuthoringExam:
    return _tagged(response, await authoring.open_exam(db, redis, user, exam_id))


@router.post("/exams/{examId}/close", operation_id="closeExam", response_model=AuthoringExam)
async def close_exam(
    user: Instructor, db: Db, redis: RedisDep, response: Response, exam_id: ExamId
) -> AuthoringExam:
    return _tagged(response, await authoring.close_exam(db, redis, user, exam_id))


@router.post("/exams/{examId}/archive", operation_id="archiveExam", response_model=AuthoringExam)
async def archive_exam(
    user: Instructor, db: Db, redis: RedisDep, response: Response, exam_id: ExamId
) -> AuthoringExam:
    return _tagged(response, await authoring.archive_exam(db, redis, user, exam_id))


@router.post(
    "/exams/{examId}/unarchive", operation_id="unarchiveExam", response_model=AuthoringExam
)
async def unarchive_exam(
    user: Instructor, db: Db, redis: RedisDep, response: Response, exam_id: ExamId
) -> AuthoringExam:
    return _tagged(response, await authoring.unarchive_exam(db, redis, user, exam_id))


# ---------- Safe Exam Browser


@router.get(
    "/exams/{examId}/seb-config",
    operation_id="downloadSebConfig",
    response_class=Response,
    responses={200: {"content": {seb_config.MEDIA_TYPE: {}}}},
)
async def download_seb_config(user: Instructor, db: Db, exam_id: ExamId) -> Response:
    return Response(
        await authoring.seb_file(db, user, exam_id),
        media_type=seb_config.MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="ky-thi-{exam_id}.seb"',
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/exams/{examId}/seb-config", operation_id="generateSebConfig", response_model=AuthoringExam
)
async def generate_seb_config(
    user: Instructor, db: Db, redis: RedisDep, response: Response, exam_id: ExamId
) -> AuthoringExam:
    return _tagged(response, await authoring.generate_seb(db, redis, user, exam_id))


async def _file_body(request: Request) -> bytes:
    """The raw body, given up as soon as it is over the limit."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > seb_config.MAX_BYTES:
            raise ProblemError(413, "SEB_FILE_TOO_LARGE", "Tệp .seb tối đa 1 MB")
    return bytes(data)


@router.put(
    "/exams/{examId}/seb-config", operation_id="uploadSebConfig", response_model=AuthoringExam
)
async def upload_seb_config(
    user: Instructor,
    db: Db,
    redis: RedisDep,
    request: Request,
    response: Response,
    exam_id: ExamId,
) -> AuthoringExam:
    data = await _file_body(request)
    return _tagged(response, await authoring.upload_seb(db, redis, user, exam_id, data))


# ---------- Attempts, grading, results


@router.get(
    "/exams/{examId}/attempts",
    operation_id="listExamAttempts",
    response_model=ExamCandidatesPage,
)
async def list_exam_attempts(
    user: Instructor,
    db: Db,
    redis: RedisDep,
    exam_id: ExamId,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Search = None,
    state: CandidateState | None = None,
    per_attempt: Annotated[bool, Query(alias="perAttempt")] = False,
) -> ExamCandidatesPage:
    flt = CandidateFilter(q=clean_query(q), state=state, per_attempt=per_attempt)
    return await grading.list_candidates(db, redis, user, exam_id, flt, cursor=cursor, limit=limit)


@router.get(
    "/exams/{examId}/regrade-candidates",
    operation_id="listRegradeCandidates",
    response_model=list[regrade.RegradeCandidate],
)
async def list_regrade_candidates(
    user: Instructor, db: Db, exam_id: ExamId
) -> list[regrade.RegradeCandidate]:
    return await regrade.candidates(db, user, exam_id)


@router.post(
    "/exams/{examId}/questions/{questionId}/regrade",
    operation_id="regradeExamQuestion",
    response_model=regrade.RegradeResult,
)
async def regrade_exam_question(
    user: Instructor,
    db: Db,
    exam_id: ExamId,
    question_id: Annotated[uuid.UUID, Path(alias="questionId")],
) -> regrade.RegradeResult:
    return await regrade.regrade(db, user, exam_id, question_id)


@router.get(
    "/authoring/exam-attempts/{attemptId}",
    operation_id="getAuthoringExamAttempt",
    response_model=GradingAttempt,
)
async def get_authoring_exam_attempt(
    user: Instructor, db: Db, redis: RedisDep, attempt_id: AttemptId
) -> GradingAttempt:
    return await grading.get_attempt(db, redis, user, attempt_id)


@router.put(
    "/exam-attempts/{attemptId}/answers/{position}/grade",
    operation_id="gradeExamAnswer",
    response_model=GradingAttempt,
)
async def grade_exam_answer(
    user: Instructor,
    db: Db,
    attempt_id: AttemptId,
    position: Annotated[int, Path(ge=1, le=1000)],
    data: GradeInput,
) -> GradingAttempt:
    return await grading.grade_answer(db, user, attempt_id, position, data)


@router.post(
    "/exams/{examId}/results/publish",
    operation_id="publishExamResults",
    response_model=AuthoringExam,
)
async def publish_exam_results(
    user: Instructor, db: Db, redis: RedisDep, response: Response, exam_id: ExamId
) -> AuthoringExam:
    return _tagged(response, await grading.publish_results(db, redis, user, exam_id))


@router.put(
    "/exams/{examId}/overrides", operation_id="setExamOverride", response_model=ExamCandidateRow
)
async def set_exam_override(
    user: Instructor, db: Db, redis: RedisDep, exam_id: ExamId, data: ExamOverrideInput
) -> ExamCandidateRow:
    return await grading.set_override(db, redis, user, exam_id, data)
