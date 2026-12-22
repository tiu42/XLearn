"""Question banks (22/12/2026). A bank belongs to a course, or to an exam without a course: an
exam of a course shares its course's bank and never owns questions. Questions and topics carry
``course_id`` or ``exam_id``, never both.

Shared by the Questions module (managing a bank) and the Exams module (a paper draws only from
its exam's bank)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import ColumnElement, and_, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.bank import Question
from xlearn_core.common.db.models.content import Course, Topic
from xlearn_core.common.db.models.exam import Exam, ExamInstructor
from xlearn_core.common.managed_courses import (
    lock_content,
    managed_by,
    managed_course,
    owned_by,
)
from xlearn_shared.problem import ProblemError


def managed_exam(user: CurrentUser) -> ColumnElement[bool]:
    """Exams whose paper one writes and grades: those of the courses one teaches, and those
    without a course one was invited to (exam_instructors); an admin manages all of them."""
    if "ADMIN" in user.roles:
        return true()
    return or_(
        Exam.course_id.in_(select(Course.id).where(managed_by(user))),
        and_(
            Exam.course_id.is_(None),
            Exam.id.in_(
                select(ExamInstructor.exam_id).where(ExamInstructor.user_id == user.user_id)
            ),
        ),
    )


def owned_exam(user: CurrentUser) -> ColumnElement[bool]:
    """Exams one owns (22/12/2026): those of the courses one owns, and those without a course
    one is the owner of. The owner sets them up, opens and closes them, picks the candidates and
    publishes the results."""
    if "ADMIN" in user.roles:
        return true()
    return or_(
        Exam.course_id.in_(select(Course.id).where(owned_by(user))),
        and_(
            Exam.course_id.is_(None),
            Exam.id.in_(
                select(ExamInstructor.exam_id).where(
                    ExamInstructor.user_id == user.user_id, ExamInstructor.is_owner
                )
            ),
        ),
    )


@dataclass(frozen=True)
class Bank:
    course_id: uuid.UUID | None = None
    exam_id: uuid.UUID | None = None

    @classmethod
    def of(cls, row: Question | Topic) -> Bank:
        return cls(course_id=row.course_id, exam_id=row.exam_id)

    @classmethod
    def of_exam(cls, exam: Exam) -> Bank:
        """The course's bank for an exam of a course, else the exam's own."""
        return cls(course_id=exam.course_id) if exam.course_id else cls(exam_id=exam.id)

    @property
    def exam_only(self) -> bool:
        """An exam's own bank: its questions are for exams, whatever else they say."""
        return self.exam_id is not None

    def owner(self) -> dict[str, uuid.UUID | None]:
        """The columns of a question or topic made in it."""
        return {"course_id": self.course_id, "exam_id": self.exam_id}

    def has_question(self) -> ColumnElement[bool]:
        if self.course_id:
            return Question.course_id == self.course_id
        return Question.exam_id == self.exam_id

    def has_topic(self) -> ColumnElement[bool]:
        if self.course_id:
            return Topic.course_id == self.course_id
        return Topic.exam_id == self.exam_id


def managed_questions(user: CurrentUser) -> ColumnElement[bool]:
    """Questions in a bank the user manages."""
    return or_(
        Question.course_id.in_(select(Course.id).where(managed_by(user))),
        Question.exam_id.in_(select(Exam.id).where(managed_exam(user))),
    )


def managed_topics(user: CurrentUser) -> ColumnElement[bool]:
    return or_(
        Topic.course_id.in_(select(Course.id).where(managed_by(user))),
        Topic.exam_id.in_(select(Exam.id).where(managed_exam(user))),
    )


async def _managed_exam(
    db: AsyncSession, user: CurrentUser, exam_id: uuid.UUID, *, lock: bool = False
) -> Exam:
    query = select(Exam).where(Exam.id == exam_id, managed_exam(user))
    if lock:
        # One writer of the bank at a time; the exam itself can still be read.
        query = query.with_for_update(of=Exam, key_share=True)
    exam: Exam | None = await db.scalar(query)
    if exam is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy kỳ thi")
    return exam


async def exam_bank(db: AsyncSession, user: CurrentUser, exam_id: uuid.UUID) -> Bank:
    """The bank of an exam the user manages; any other exam answers 404."""
    return Bank.of_exam(await _managed_exam(db, user, exam_id))


async def check_bank(
    db: AsyncSession, user: CurrentUser, bank: Bank, *, lock: bool = False
) -> None:
    """404 unless the user manages the bank. ``lock``: held until commit, for one writer at a
    time (topic names); a course's bank is held as its content (quizzes are edited under it)."""
    if bank.course_id:
        if lock:
            await lock_content(db, user, bank.course_id)
        else:
            await managed_course(db, user, bank.course_id)
    else:
        assert bank.exam_id is not None
        await _managed_exam(db, user, bank.exam_id, lock=lock)
