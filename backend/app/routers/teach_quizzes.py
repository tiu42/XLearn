"""Soạn bài kiểm tra (giảng viên): tên, cài đặt và bộ câu hỏi của một bài kiểm tra.

- Bài kiểm tra là bài học lesson_type 'quiz'; {lesson_id} trong đường dẫn là id bài học đó.
- Xem: mọi giảng viên phụ trách (kể cả trợ giảng). Sửa: giảng viên chính, đồng giảng dạy, admin.
- PUT gửi toàn bộ bài kiểm tra (như autosave bài làm): câu / phương án có id được sửa, không có id được thêm,
  không còn trong danh sách bị xóa.
- Câu hoặc phương án đã có học viên trả lời thì không xóa được (bài làm cũ tham chiếu tới nó) và câu đó
  không đổi được dạng → 409. Sửa nội dung, đáp án đúng, điểm vẫn được, nhưng không chấm lại các lượt đã nộp.
- Câu chưa chọn đáp án đúng vẫn lưu được (soạn dở); giao diện nhắc giảng viên.
- Xóa bài kiểm tra = xóa bài học (DELETE /teach/courses/{id}/lessons/{lesson_id}, xóa mềm).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..deps import require_course_instructor
from ..logging_utils import log_event
from ..models import (
    Lesson,
    Quiz,
    QuizAttempt,
    QuizAttemptAnswer,
    QuizAttemptTextAnswer,
    QuizOption,
    QuizQuestion,
    User,
)
from ..quiz import SINGLE_CHOICE_TYPES, aware
from ..schemas import TeachQuizDetailOut, TeachQuizEditIn, TeachQuizOptionOut, TeachQuizQuestionOut
from .teach_courses import can_edit, load_course, load_editable_course

router = APIRouter(prefix="/teach/courses/{course_id}/quizzes", tags=["instructor: quiz"])

_FORBIDDEN = "Trợ giảng không được sửa nội dung khóa học"
_NOT_FOUND = {404: {"description": "Không có bài kiểm tra trong khóa (hoặc đã xóa)"}}


def _quiz_lesson(db: Session, course_id: int, lesson_id: int) -> Lesson:
    lesson = db.scalars(select(Lesson).where(Lesson.id == lesson_id).options(
        selectinload(Lesson.quiz).selectinload(Quiz.questions).selectinload(QuizQuestion.options))).one_or_none()
    if (lesson is None or lesson.course_id != course_id or lesson.deleted_at is not None
            or lesson.lesson_type != "quiz" or lesson.quiz is None):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Không tìm thấy bài kiểm tra")
    return lesson


def _answered(db: Session, quiz_id: int) -> tuple[set[int], set[int]]:
    """(id câu, id phương án) đã có trong bài làm của học viên, kể cả lượt đang làm."""
    in_quiz = select(QuizQuestion.id).where(QuizQuestion.quiz_id == quiz_id)
    rows = db.execute(select(QuizAttemptAnswer.question_id, QuizAttemptAnswer.option_id)
                      .where(QuizAttemptAnswer.question_id.in_(in_quiz))).all()
    texts = db.scalars(select(QuizAttemptTextAnswer.question_id)
                       .where(QuizAttemptTextAnswer.question_id.in_(in_quiz)))
    return {q for q, _ in rows} | set(texts), {o for _, o in rows}


def _detail(db: Session, lesson: Lesson, editable: bool) -> TeachQuizDetailOut:
    quiz = lesson.quiz
    answered, _ = _answered(db, quiz.lesson_id)
    attempts = db.scalar(select(func.count()).where(QuizAttempt.quiz_id == quiz.lesson_id))
    return TeachQuizDetailOut(
        lesson_id=lesson.id, section_id=lesson.section_id, title=lesson.title, status=lesson.status,
        can_edit=editable, is_graded=quiz.is_graded, pass_score_percent=float(quiz.pass_score_percent),
        time_limit_seconds=quiz.time_limit_seconds, max_attempts=quiz.max_attempts,
        shuffle_questions=quiz.shuffle_questions, opens_at=aware(quiz.opens_at), closes_at=aware(quiz.closes_at),
        review_policy=quiz.review_policy, attempt_count=attempts,
        questions=[TeachQuizQuestionOut(
            id=q.id, question_type=q.question_type, content=q.content, explanation=q.explanation, points=q.points,
            options=[TeachQuizOptionOut(id=o.id, content=o.content, is_correct=o.is_correct) for o in q.options],
            answered=q.id in answered,
        ) for q in quiz.questions],
    )


@router.get("/{lesson_id}", response_model=TeachQuizDetailOut, responses=_NOT_FOUND)
def get_quiz(
    course_id: int,
    lesson_id: int,
    user: User = Depends(require_course_instructor),
    db: Session = Depends(get_db),
):
    """Bài kiểm tra kèm cài đặt, câu hỏi và đáp án đúng."""
    _, my_role, is_admin = load_course(db, user, course_id)
    return _detail(db, _quiz_lesson(db, course_id, lesson_id), can_edit(my_role, is_admin))


def _short(text: str) -> str:
    return text if len(text) <= 60 else text[:57] + "…"


def _check(body: TeachQuizEditIn, quiz: Quiz, answered_q: set[int], answered_o: set[int]) -> None:
    """Kiểm tra bộ câu hỏi gửi lên so với bộ đang lưu; sai → 422, đụng bài làm của học viên → 409."""
    opens, closes = aware(body.opens_at), aware(body.closes_at)
    if opens and closes and closes <= opens:
        raise HTTPException(422, detail="Giờ đóng phải sau giờ mở")

    existing = {q.id: q for q in quiz.questions}
    seen: set[int] = set()
    for n, q in enumerate(body.questions, start=1):
        if not q.content.strip():
            raise HTTPException(422, detail=f"Câu {n}: chưa nhập nội dung câu hỏi")
        if q.id is not None:
            if q.id not in existing or q.id in seen:
                raise HTTPException(422, detail=f"Câu {n}: câu hỏi không thuộc bài kiểm tra này")
            seen.add(q.id)
            if q.id in answered_q and q.question_type != existing[q.id].question_type:
                raise HTTPException(409, detail=f"Câu {n} đã có học viên trả lời nên không đổi được dạng câu")

        short = q.question_type == "short_text"
        if any(not o.content.strip() for o in q.options):
            raise HTTPException(422, detail=f"Câu {n}: còn {'đáp án chấp nhận' if short else 'phương án'} để trống")
        if short and not q.options:
            raise HTTPException(422, detail=f"Câu {n}: cần ít nhất một đáp án chấp nhận")
        if q.question_type == "true_false" and len(q.options) != 2:
            raise HTTPException(422, detail=f"Câu {n}: câu đúng / sai có đúng 2 phương án")
        if not short and len(q.options) < 2:
            raise HTTPException(422, detail=f"Câu {n}: cần ít nhất 2 phương án")
        if q.question_type in SINGLE_CHOICE_TYPES and sum(o.is_correct for o in q.options) > 1:
            raise HTTPException(422, detail=f"Câu {n}: chỉ được có một đáp án đúng")

        old = {o.id: o for o in existing[q.id].options} if q.id is not None else {}
        ids = [o.id for o in q.options if o.id is not None]
        if len(ids) != len(set(ids)) or not set(ids) <= set(old):
            raise HTTPException(422, detail=f"Câu {n}: phương án không thuộc câu hỏi này")
        for oid in set(old) - set(ids):
            if oid in answered_o:
                raise HTTPException(409, detail=f"Câu {n}: phương án “{_short(old[oid].content)}” đã có học viên "
                                                "chọn nên không xóa được. Hãy sửa nội dung thay vì xóa.")

    for qid in set(existing) - seen:
        if qid in answered_q:
            raise HTTPException(409, detail=f"Câu “{_short(existing[qid].content)}” đã có học viên trả lời nên "
                                            "không xóa được. Hãy sửa nội dung hoặc đặt điểm 0.")


@router.put("/{lesson_id}", response_model=TeachQuizDetailOut,
            responses={**_NOT_FOUND, 409: {"description": "Xóa / đổi dạng câu đã có học viên trả lời"},
                       422: {"description": "Câu hỏi hoặc cài đặt không hợp lệ"}})
def save_quiz(
    course_id: int,
    lesson_id: int,
    body: TeachQuizEditIn,
    user: User = Depends(require_course_instructor),
    db: Session = Depends(get_db),
):
    """Lưu toàn bộ bài kiểm tra: tên, cài đặt, câu hỏi theo thứ tự gửi lên."""
    load_editable_course(db, user, course_id, _FORBIDDEN)
    lesson = _quiz_lesson(db, course_id, lesson_id)
    quiz = lesson.quiz
    _check(body, quiz, *_answered(db, quiz.lesson_id))

    lesson.title = body.title
    quiz.is_graded, quiz.pass_score_percent = body.is_graded, body.pass_score_percent
    quiz.time_limit_seconds, quiz.max_attempts = body.time_limit_seconds, body.max_attempts
    quiz.shuffle_questions, quiz.review_policy = body.shuffle_questions, body.review_policy
    quiz.opens_at, quiz.closes_at = body.opens_at, body.closes_at

    existing = {q.id: q for q in quiz.questions}
    questions = []
    for i, data in enumerate(body.questions):
        q = existing[data.id] if data.id is not None else QuizQuestion()
        q.question_type, q.content, q.points, q.sort_order = data.question_type, data.content.strip(), data.points, i
        q.explanation = (data.explanation or "").strip() or None
        old = {o.id: o for o in q.options}
        options = []
        for k, od in enumerate(data.options):
            o = old[od.id] if od.id is not None else QuizOption()
            # short_text: mọi quiz_options của câu là đáp án được chấp nhận
            o.content, o.sort_order = od.content.strip(), k
            o.is_correct = True if data.question_type == "short_text" else od.is_correct
            options.append(o)
        q.options = options  # phương án bị bỏ ra khỏi danh sách → xóa (delete-orphan)
        questions.append(q)
    quiz.questions = questions  # câu bị bỏ ra khỏi danh sách → xóa
    db.commit()
    log_event("quiz_updated", course_id=course_id, lesson_id=lesson.id, by=user.id, questions=len(questions))
    db.expire_all()
    return _detail(db, _quiz_lesson(db, course_id, lesson_id), True)
