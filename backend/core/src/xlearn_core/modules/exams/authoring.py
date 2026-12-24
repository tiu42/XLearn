"""Setting up an exam (UC-20 steps 1 to 5): its settings, its paper, its candidates, publishing,
opening and closing by hand, and its .seb file. Grading and results are in grading.py. No AI
anywhere (NFR-AI-08).

Every change holds the exam (repository.find_exam, lock) so that it cannot change between the
check for attempts and the write. Lock order everywhere: exam, attempts, enrollments.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import delete, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, course_covers, instructors
from xlearn_core.common.auth.deps import CurrentUser
from xlearn_core.common.db.models.bank import QuestionDifficulty
from xlearn_core.common.db.models.content import Course
from xlearn_core.common.db.models.exam import (
    Exam,
    ExamAssignee,
    ExamInstructor,
    ExamQuestion,
    ExamRule,
    ExamStatus,
    SebConfigSource,
)
from xlearn_core.common.managed_courses import owned_course
from xlearn_core.common.pagination import Cursor, PageInfo
from xlearn_core.common.question_banks import owned_exam
from xlearn_core.modules.exams import attempts, exam_lock, seb_config
from xlearn_core.modules.exams import authoring_repository as repository
from xlearn_core.modules.exams.authoring_repository import AttemptCounts, ExamFilter
from xlearn_core.modules.exams.authoring_schemas import (
    AuthoringExam,
    AuthoringExamCounts,
    AuthoringExamRow,
    AuthoringExamsPage,
    AuthoringExamState,
    AuthoringExamStats,
    ExamAssigneesInput,
    ExamCourseRef,
    ExamCourseTarget,
    ExamDepartmentTarget,
    ExamFixedQuestion,
    ExamGroupTarget,
    ExamInput,
    ExamIssue,
    ExamIssueCode,
    ExamPatch,
    ExamPeople,
    ExamPerson,
    ExamQuestionsInput,
    ExamQuestionSources,
    ExamRuleOut,
    ExamTargets,
    ExamTopicSource,
    SebConfigInfo,
)
from xlearn_core.settings import get_settings
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError

# What may still change once someone has taken the exam (UC-20 3a).
_ALWAYS_EDITABLE = {
    "open_at",
    "close_at",
    "publish_on_submit",
    "review_mode",
    "review_show_correctness",
    "review_show_answer",
    "review_show_explanation",
}
PEOPLE_FOUND = 20


def now_utc() -> datetime:
    return datetime.now(UTC)


def etag(updated_at: datetime) -> str:
    return f'"{updated_at.astimezone(UTC).isoformat()}"'


def check_version(exam: Exam, if_match: str) -> None:
    if if_match.removeprefix("W/") != etag(exam.updated_at):
        raise ProblemError(412, "PRECONDITION_FAILED", "Kỳ thi vừa được sửa ở nơi khác")


def _invalid(field: str, code: str) -> ProblemError:
    return ProblemError(
        400,
        "VALIDATION_FAILED",
        "Dữ liệu không hợp lệ",
        errors=[FieldError(field=field, code=code)],
    )


def state_of(exam: Exam, now: datetime) -> AuthoringExamState:
    """``repository.state_sql`` for one exam already read."""
    if exam.status != ExamStatus.PUBLISHED:
        return AuthoringExamState(exam.status.value)
    if exam.close_at is not None and exam.close_at <= now:
        return AuthoringExamState.ENDED
    if exam.open_at is not None and exam.open_at <= now:
        return AuthoringExamState.ONGOING
    return AuthoringExamState.UPCOMING


async def managed(
    db: AsyncSession,
    user: CurrentUser,
    exam_id: uuid.UUID,
    *,
    lock: bool = False,
    owner: bool = False,
) -> Exam:
    """An exam the user does not manage answers 404, like one that does not exist. ``owner``:
    403 NOT_EXAM_OWNER unless the user also owns it (22/12/2026)."""
    exam = await repository.find_exam(db, user, exam_id, lock=lock)
    if exam is None:
        raise ProblemError(404, "NOT_FOUND", "Không tìm thấy kỳ thi")
    if owner and not await owns_exam(db, user, exam.id):
        raise not_exam_owner()
    return exam


def not_exam_owner() -> ProblemError:
    return ProblemError(
        403, "NOT_EXAM_OWNER", "Chỉ quản lý đào tạo phụ trách kỳ thi mới làm được việc này"
    )


async def owns_exam(db: AsyncSession, user: CurrentUser, exam_id: uuid.UUID) -> bool:
    return bool(await db.scalar(select(exists().where(Exam.id == exam_id, owned_exam(user)))))


async def _attempt_counts(db: AsyncSession, exam: Exam) -> AttemptCounts:
    return (await repository.count_attempts(db, [exam.id])).get(exam.id, AttemptCounts())


def _course_ref(course: Course | None) -> ExamCourseRef | None:
    return ExamCourseRef(id=course.id, title=course.title, code=course.code) if course else None


# ---------- Reading


async def list_exams(
    db: AsyncSession, user: CurrentUser, flt: ExamFilter, *, cursor: str | None, limit: int
) -> AuthoringExamsPage:
    now = now_utc()
    rows, counts = await repository.list_exams(
        db,
        user,
        flt,
        now=now,
        cursor=Cursor.decode(cursor) if cursor else None,
        limit=limit + 1,  # one extra row tells whether there is a next page
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    ids = [row.exam.id for row in rows]
    candidates = await repository.count_candidates(db, ids)
    taken = await repository.count_attempts(db, ids)
    stats = await repository.list_stats(db, user, now)
    covers = await course_covers.signed_urls(
        db,
        {
            row.exam.id: row.exam.cover_image_id
            or (row.course.cover_image_id if row.course else None)
            for row in rows
        },
    )
    total = sum(counts.values())
    items = []
    for row in rows:
        exam, attempt_counts = row.exam, taken.get(row.exam.id, AttemptCounts())
        items.append(
            AuthoringExamRow(
                id=exam.id,
                title=exam.title,
                cover_url=covers.get(exam.id),
                course=_course_ref(row.course),
                state=row.state,
                open_at=exam.open_at,
                close_at=exam.close_at,
                require_seb=exam.require_seb,
                candidate_count=candidates.get(exam.id, 0),
                submitted_count=attempt_counts.submitted_users,
                pending_grading_count=attempt_counts.pending,
                results_published=exam.results_published_at is not None,
                updated_at=exam.updated_at,
            )
        )
    last = rows[-1].exam if has_more else None
    return AuthoringExamsPage(
        items=items,
        page=PageInfo(
            next_cursor=Cursor(0, last.created_at, last.id).encode() if last else None,
            has_more=has_more,
        ),
        total_count=counts.get(flt.state, 0) if flt.state else total,
        counts=AuthoringExamCounts(
            all=total,
            draft=counts.get(AuthoringExamState.DRAFT, 0),
            upcoming=counts.get(AuthoringExamState.UPCOMING, 0),
            ongoing=counts.get(AuthoringExamState.ONGOING, 0),
            ended=counts.get(AuthoringExamState.ENDED, 0),
            archived=counts.get(AuthoringExamState.ARCHIVED, 0),
        ),
        stats=AuthoringExamStats(
            ongoing_count=stats.ongoing,
            upcoming_count=stats.upcoming,
            next_open_at=stats.next_open_at,
            pending_answer_count=stats.pending_answers,
            unpublished_results_count=stats.unpublished_results,
        ),
    )


async def _rules_of(
    db: AsyncSession, exam: Exam, fixed: Collection[uuid.UUID]
) -> list[ExamRuleOut]:
    """Each rule with what it can count on. Questions are drawn rule by rule and never twice, so
    a question of two topics may be gone when its second rule comes: what earlier rules could
    take of the same questions is subtracted, so that no draw can ever come up short."""
    found = await repository.rules(db, exam.id)
    pools = await repository.pools(db, {topic.id for _, topic in found})
    earlier: list[tuple[set[uuid.UUID], int]] = []
    out = []
    for rule, topic in found:
        pool = {
            question_id
            for question_id, difficulty in pools.get(topic.id, {}).items()
            if rule.difficulty in (None, difficulty) and question_id not in fixed
        }
        taken = sum(min(count, len(pool & other)) for other, count in earlier)
        shared = len(pool & set().union(*(other for other, _ in earlier)))
        available = len(pool) - min(taken, shared)
        earlier.append((pool, rule.question_count))
        out.append(
            ExamRuleOut(
                topic_id=topic.id,
                topic_name=topic.name,
                difficulty=rule.difficulty,
                question_count=rule.question_count,
                points_each=float(rule.points_each),
                available=available,
                missing=max(0, rule.question_count - available),
            )
        )
    return out


def person_out(user: Any, department: str | None) -> ExamPerson:
    return ExamPerson(
        id=user.id, full_name=user.full_name, email=user.email, department_name=department
    )


async def _targets_of(db: AsyncSession, exam: Exam) -> ExamTargets:
    counts = await repository.count_by_target(db, exam.id)
    out = ExamTargets(courses=[], departments=[], groups=[], people=[])
    for assignee, course, department, user, own, group in await repository.list_targets(
        db, exam.id
    ):
        n = counts.get(assignee.id, 0)
        if group:
            out.groups.append(
                ExamGroupTarget(id=group.id, name=group.name, type=group.type, candidate_count=n)
            )
        elif assignee.group_id:
            continue  # a deleted group: reaches nobody, dropped at the next save
        elif course:
            out.courses.append(
                ExamCourseTarget(id=course.id, title=course.title, candidate_count=n)
            )
        elif department:
            out.departments.append(
                ExamDepartmentTarget(id=department.id, name=department.name, candidate_count=n)
            )
        else:
            out.people.append(person_out(user, own))
    return out


def _issues(
    exam: Exam,
    fixed: list[ExamFixedQuestion],
    rules: list[ExamRuleOut],
    total_points: float,
    candidate_count: int,
    now: datetime,
) -> list[ExamIssue]:
    """Why the exam cannot be published (UC-20 step 5)."""
    out: list[ExamIssue] = []
    if not fixed and not rules:
        out.append(ExamIssue(code=ExamIssueCode.NO_QUESTIONS, field="fixed"))
    elif total_points <= 0:
        out.append(ExamIssue(code=ExamIssueCode.NO_POINTS, field="fixed"))
    out += [
        ExamIssue(code=ExamIssueCode.QUESTION_NOT_USABLE, field=f"fixed.{i}")
        for i, question in enumerate(fixed)
        if not question.usable
    ]
    out += [
        ExamIssue(code=ExamIssueCode.NOT_ENOUGH_QUESTIONS, field=f"rules.{i}")
        for i, rule in enumerate(rules)
        if rule.missing
    ]
    if candidate_count == 0:
        out.append(ExamIssue(code=ExamIssueCode.NO_CANDIDATES, field="assignees"))
    if exam.status == ExamStatus.DRAFT and exam.close_at is not None and exam.close_at <= now:
        out.append(ExamIssue(code=ExamIssueCode.CLOSE_IN_PAST, field="closeAt"))
    return out


async def view_of(db: AsyncSession, user: CurrentUser, exam: Exam) -> AuthoringExam:
    now = now_utc()
    course = await db.get(Course, exam.course_id) if exam.course_id else None
    fixed = [
        ExamFixedQuestion(
            question_id=question.id,
            points=float(row.points),
            stem=version.stem,
            type=question.type,
            difficulty=question.difficulty,
            usable=usable,
        )
        for row, question, version, usable in await repository.fixed_questions(db, exam.id)
    ]
    rules = await _rules_of(db, exam, {q.question_id for q in fixed})
    total = sum((Decimal(str(q.points)) for q in fixed), Decimal(0)) + sum(
        (Decimal(str(r.points_each)) * r.question_count for r in rules), Decimal(0)
    )
    candidates = (await repository.count_candidates(db, [exam.id])).get(exam.id, 0)
    counts = await _attempt_counts(db, exam)
    draft = exam.status == ExamStatus.DRAFT
    images = {exam.id: exam.cover_image_id}
    if course:
        images[course.id] = course.cover_image_id
    covers = await course_covers.signed_urls(db, images)
    return AuthoringExam(
        id=exam.id,
        title=exam.title,
        description=exam.description,
        cover_url=covers.get(exam.id),
        course_cover_url=covers.get(course.id) if course else None,
        course=_course_ref(course),
        state=state_of(exam, now),
        open_at=exam.open_at,
        close_at=exam.close_at,
        duration_minutes=exam.duration_minutes,
        max_attempts=exam.max_attempts,
        grading_method=exam.grading_method,
        pass_score_pct=float(exam.pass_score_pct),
        shuffle_questions=exam.shuffle_questions,
        shuffle_options=exam.shuffle_options,
        publish_on_submit=exam.publish_on_submit,
        results_published_at=exam.results_published_at,
        review_mode=exam.review_mode,
        review_show_correctness=exam.review_show_correctness,
        review_show_answer=exam.review_show_answer,
        review_show_explanation=exam.review_show_explanation,
        require_seb=exam.require_seb,
        seb_config=SebConfigInfo(
            source=SebConfigSource(exam.seb_config_source),
            config_key=exam.seb_config_key,
            created_at=exam.seb_config_at,
        )
        if exam.seb_config_source and exam.seb_config_key and exam.seb_config_at
        else None,
        seb_browser_exam_keys=exam.seb_browser_exam_keys or [],
        seb_quit_url=exam.seb_quit_url,
        issues_certificate=exam.issues_certificate,
        certificate_validity_months=exam.certificate_validity_months,
        published_at=exam.published_at,
        updated_at=exam.updated_at,
        fixed=fixed,
        rules=rules,
        question_count=len(fixed) + sum(r.question_count for r in rules),
        total_points=float(total),
        targets=await _targets_of(db, exam),
        candidate_count=candidates,
        attempt_count=counts.attempts,
        pending_grading_count=counts.pending,
        is_final_exam=await repository.is_final_exam(db, exam.id),
        my_role="OWNER" if await owns_exam(db, user, exam.id) else "INSTRUCTOR",
        instructors=instructors.view(await repository.list_instructors(db, exam)),
        can_delete=draft and not await repository.used_by_a_course(db, exam.id),
        issues=_issues(exam, fixed, rules, float(total), candidates, now)
        if exam.status != ExamStatus.ARCHIVED
        else [],
    )


async def get_exam(db: AsyncSession, user: CurrentUser, exam_id: uuid.UUID) -> AuthoringExam:
    return await view_of(db, user, await managed(db, user, exam_id))


async def question_sources(
    db: AsyncSession, user: CurrentUser, exam_id: uuid.UUID
) -> ExamQuestionSources:
    """The topics of the exam's bank to draw from: its course's, or its own (question_banks)."""
    exam = await managed(db, user, exam_id)
    return ExamQuestionSources(
        items=[
            ExamTopicSource(
                id=topic.id,
                name=topic.name,
                easy=counts.get(QuestionDifficulty.EASY, 0),
                medium=counts.get(QuestionDifficulty.MEDIUM, 0),
                hard=counts.get(QuestionDifficulty.HARD, 0),
            )
            for topic, counts in await repository.question_sources(db, exam)
        ]
    )


async def search_people(db: AsyncSession, q: str | None) -> ExamPeople:
    rows = await repository.search_people(db, q, PEOPLE_FOUND)
    return ExamPeople(items=[person_out(user, department) for user, department in rows])


# ---------- Changing


async def save(
    db: AsyncSession, user: CurrentUser, exam: Exam, *, check: bool = False
) -> AuthoringExam:
    """The caller commits. ``check``: an exam learners can see must stay fit to be taken, so what
    publishing refuses is refused here too."""
    exam.updated_at = (await db.scalars(select(func.clock_timestamp()))).one()
    await db.flush()
    view = await view_of(db, user, exam)
    if check and exam.status == ExamStatus.PUBLISHED and view.issues:
        raise _not_ready(view.issues)
    return view


def _not_ready(issues: list[ExamIssue]) -> ProblemError:
    return ProblemError(
        422,
        "EXAM_NOT_READY",
        "Kỳ thi chưa đủ điều kiện xuất bản",
        errors=[FieldError(field=issue.field, code=issue.code.value) for issue in issues],
    )


async def commit(
    db: AsyncSession, redis: Redis, view: AuthoringExam, affected: Collection[uuid.UUID] = ()
) -> AuthoringExam:
    """Then the AI is unlocked for those whose attempt ended (exam_lock)."""
    await db.commit()
    now = now_utc()
    for user_id in set(affected):
        await exam_lock.refresh(db, redis, user_id, now)
    return view


async def _check_unlocked(db: AsyncSession, exam: Exam) -> None:
    """UC-20 3a: everyone who takes the exam gets the same one."""
    if (await _attempt_counts(db, exam)).attempts:
        raise ProblemError(409, "EXAM_HAS_ATTEMPTS", "Kỳ thi đã có người làm")


def _check_not_archived(exam: Exam) -> None:
    if exam.status == ExamStatus.ARCHIVED:
        raise ProblemError(409, "EXAM_ARCHIVED", "Kỳ thi đã lưu trữ")


def _apply(exam: Exam, patch: ExamPatch) -> set[str]:
    """Copies what was sent; the fields whose value is new."""
    changed = set()
    for name in patch.model_fields_set - {"course_id"}:
        value = getattr(patch, name)
        if name == "pass_score_pct":
            value = Decimal(str(value))
        elif value == "":  # an emptied text is none
            value = None
        if (getattr(exam, name) or None) != (value or None):
            changed.add(name)
        setattr(exam, name, value)
    if exam.open_at and exam.close_at and exam.close_at <= exam.open_at:
        raise _invalid("closeAt", "CLOSE_BEFORE_OPEN")
    if not exam.issues_certificate:
        exam.certificate_validity_months = None
    return changed


def _generate_seb(exam: Exam, now: datetime) -> None:
    exam.seb_config, exam.seb_config_key = seb_config.generate(
        get_settings().public_web_url, exam.id, exam.seb_quit_url
    )
    exam.seb_config_source = SebConfigSource.GENERATED.value
    exam.seb_config_at = now


def _keep_seb_current(exam: Exam, changed: set[str], now: datetime) -> None:
    """An exam that needs SEB always has a file; one made here follows the exam's settings."""
    made_here = exam.seb_config_source == SebConfigSource.GENERATED.value
    if (exam.require_seb and exam.seb_config_key is None) or (
        made_here and "seb_quit_url" in changed
    ):
        _generate_seb(exam, now)


async def create_exam(
    db: AsyncSession, redis: Redis, user: CurrentUser, data: ExamInput
) -> AuthoringExam:
    """By a training manager. An exam of a course is the course owner's; another one is its
    creator's (22/12/2026)."""
    if data.course_id:
        await owned_course(db, user, data.course_id)
    exam = Exam(
        id=uuid7(), course_id=data.course_id, status=ExamStatus.DRAFT, created_by=user.user_id
    )
    changed = _apply(exam, data)
    _keep_seb_current(exam, changed, now_utc())
    db.add(exam)
    await db.flush()
    await db.refresh(exam)  # the defaults the database filled in
    if exam.course_id is None:
        db.add(
            ExamInstructor(
                exam_id=exam.id, user_id=user.user_id, is_owner=True, assigned_by=user.user_id
            )
        )
        await db.flush()
    return await commit(db, redis, await save(db, user, exam))


async def update_exam(
    db: AsyncSession,
    redis: Redis,
    user: CurrentUser,
    exam_id: uuid.UUID,
    patch: ExamPatch,
    if_match: str,
) -> AuthoringExam:
    now = now_utc()
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    check_version(exam, if_match)
    _check_not_archived(exam)
    # By the times that held until now: a later closing time must not revive an attempt.
    affected = await attempts.submit_due(db, exam, now)
    changed = _apply(exam, patch)
    if changed - _ALWAYS_EDITABLE:
        await _check_unlocked(db, exam)
    _keep_seb_current(exam, changed, now)
    if "close_at" in changed:
        affected += await _follow_close(db, exam, now)
    if "publish_on_submit" in changed and exam.status == ExamStatus.PUBLISHED:
        await _switch_publishing(db, exam, now)
    return await commit(db, redis, await save(db, user, exam), affected)


async def _follow_close(db: AsyncSession, exam: Exam, now: datetime) -> list[uuid.UUID]:
    """After the closing time moved: attempts it cuts are submitted, and the AI lock of the
    others follows their new end."""
    running = await attempts.running(db, exam)
    await attempts.submit_due(db, exam, now)
    return running


async def _switch_publishing(db: AsyncSession, exam: Exam, now: datetime) -> None:
    """Publishing on submit is having the results published already. Going back is possible
    until someone could have seen a score."""
    if exam.publish_on_submit:
        await attempts.publish_results(db, exam, now)
    elif exam.results_published_at is not None:
        if (await _attempt_counts(db, exam)).submitted_users:
            raise ProblemError(409, "RESULTS_PUBLISHED", "Điểm đã được công bố")
        exam.results_published_at = None


async def delete_exam(db: AsyncSession, user: CurrentUser, exam_id: uuid.UUID) -> None:
    """Only a draft: nobody can have seen or taken it. A published exam is archived instead."""
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    if (
        exam.status != ExamStatus.DRAFT
        or (await _attempt_counts(db, exam)).attempts
        or await repository.used_by_a_course(db, exam.id)
    ):
        raise ProblemError(409, "EXAM_IN_USE", "Không xóa được kỳ thi này")
    audit.record(db, user.user_id, "exam.delete", "exam", exam.id, before={"title": exam.title})
    await repository.clear_paper(db, exam.id)
    await repository.delete_bank(db, exam.id)
    await repository.clear_targets(db, exam.id)
    await db.execute(delete(ExamInstructor).where(ExamInstructor.exam_id == exam.id))
    await db.delete(exam)
    await db.commit()


# ---------- The paper (step 3)


async def set_questions(
    db: AsyncSession,
    redis: Redis,
    user: CurrentUser,
    exam_id: uuid.UUID,
    data: ExamQuestionsInput,
    if_match: str,
) -> AuthoringExam:
    """The whole paper. A question or topic already in it may stay even if it is no longer
    usable, which the view tells; a new one must be. A draft may be short of questions."""
    exam = await managed(db, user, exam_id, lock=True)
    check_version(exam, if_match)
    _check_not_archived(exam)
    await _check_unlocked(db, exam)
    wanted = {q.question_id for q in data.fixed}
    kept = {question.id for _, question, *_ in await repository.fixed_questions(db, exam.id)}
    known = kept | await repository.usable_questions(db, exam, wanted)
    errors = [
        FieldError(field=f"fixed.{i}.questionId", code="QUESTION_NOT_USABLE")
        for i, q in enumerate(data.fixed)
        if q.question_id not in known
    ]
    topics = {topic.id for _, topic in await repository.rules(db, exam.id)}
    topics |= await repository.usable_topics(db, exam, {r.topic_id for r in data.rules})
    errors += [
        FieldError(field=f"rules.{i}.topicId", code="NOT_FOUND")
        for i, r in enumerate(data.rules)
        if r.topic_id not in topics
    ]
    if errors:
        raise ProblemError(422, "QUESTION_NOT_USABLE", "Có câu hỏi không dùng được", errors=errors)
    await repository.clear_paper(db, exam.id)
    for position, question in enumerate(data.fixed, start=1):
        db.add(
            ExamQuestion(
                exam_id=exam.id,
                question_id=question.question_id,
                position=position,
                points=Decimal(str(question.points)),
            )
        )
    # Rules are drawn in the order of their ids.
    ids = sorted(uuid7() for _ in data.rules)
    for id_, rule in zip(ids, data.rules, strict=True):
        db.add(
            ExamRule(
                id=id_,
                exam_id=exam.id,
                topic_id=rule.topic_id,
                difficulty=rule.difficulty,
                question_count=rule.question_count,
                points_each=Decimal(str(rule.points_each)),
            )
        )
    return await commit(db, redis, await save(db, user, exam, check=True))


# ---------- Cover (24/12/2026)


async def set_cover(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID, data: bytes
) -> AuthoringExam:
    """Allowed once someone has taken the exam: candidates do not see it."""
    # Asked first without a lock: preparing an image is slow and must not hold the row.
    _check_not_archived(await managed(db, user, exam_id, owner=True))
    await db.rollback()
    cover = await course_covers.store(exam_id, data)
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    _check_not_archived(exam)
    exam.cover_image_id = await course_covers.asset_id(db, cover, user.user_id)
    return await commit(db, redis, await save(db, user, exam))


async def remove_cover(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID
) -> AuthoringExam:
    """The file stays in storage, so the links given out keep working until they expire."""
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    _check_not_archived(exam)
    exam.cover_image_id = None
    return await commit(db, redis, await save(db, user, exam))


# ---------- Candidates (step 4)


async def set_assignees(
    db: AsyncSession,
    redis: Redis,
    user: CurrentUser,
    exam_id: uuid.UUID,
    data: ExamAssigneesInput,
    if_match: str,
) -> AuthoringExam:
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    check_version(exam, if_match)
    _check_not_archived(exam)
    await _check_unlocked(db, exam)
    courses, departments, groups, people = (
        set(data.course_ids),
        set(data.department_ids),
        set(data.group_ids),
        set(data.user_ids),
    )
    now_there = [assignee for assignee, *_ in await repository.list_targets(db, exam.id)]
    known_courses = {a.course_id for a in now_there} | await repository.managed_course_ids(
        db, user, courses
    )
    known_people = {a.user_id for a in now_there} | await repository.active_user_ids(db, people)
    if courses - known_courses:
        raise _invalid("courseIds", "NOT_FOUND")
    if departments - await repository.department_ids(db, departments):
        raise _invalid("departmentIds", "NOT_FOUND")
    if groups - await repository.group_ids(db, groups):
        raise _invalid("groupIds", "NOT_FOUND")
    if people - known_people:
        raise _invalid("userIds", "NOT_FOUND")
    await repository.clear_targets(db, exam.id)
    for course_id in courses:
        db.add(ExamAssignee(id=uuid7(), exam_id=exam.id, course_id=course_id))
    for department_id in departments:
        db.add(ExamAssignee(id=uuid7(), exam_id=exam.id, department_id=department_id))
    for group_id in groups:
        db.add(ExamAssignee(id=uuid7(), exam_id=exam.id, group_id=group_id))
    for user_id in people:
        db.add(ExamAssignee(id=uuid7(), exam_id=exam.id, user_id=user_id))
    return await commit(db, redis, await save(db, user, exam, check=True))


# ---------- Publishing, opening, closing, archiving (step 5)


def _check_published(exam: Exam) -> None:
    if exam.status != ExamStatus.PUBLISHED:
        raise ProblemError(409, "EXAM_NOT_PUBLISHED", "Kỳ thi chưa xuất bản hoặc đã lưu trữ")


async def publish_exam(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID
) -> AuthoringExam:
    """Candidates see it from now on, and can take it between its times."""
    now = now_utc()
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    if exam.status != ExamStatus.DRAFT:
        raise ProblemError(409, "EXAM_NOT_DRAFT", "Kỳ thi đã xuất bản")
    issues = (await view_of(db, user, exam)).issues
    if issues:
        raise _not_ready(issues)
    exam.status = ExamStatus.PUBLISHED
    exam.published_at = now
    if exam.publish_on_submit:
        exam.results_published_at = now
    audit.record(db, user.user_id, "exam.publish", "exam", exam.id)
    return await commit(db, redis, await save(db, user, exam))


async def open_exam(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID
) -> AuthoringExam:
    """Now, whatever was scheduled. An exam already over opens again until closed by hand;
    attempts its closing ended stay submitted."""
    now = now_utc()
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    _check_published(exam)
    if state_of(exam, now) == AuthoringExamState.ONGOING:
        raise ProblemError(409, "EXAM_ALREADY_OPEN", "Kỳ thi đang mở")
    affected = await attempts.submit_due(db, exam, now)
    before = _times(exam)
    if exam.close_at is not None and exam.close_at <= now:
        exam.close_at = None
    exam.open_at = now
    audit.record(db, user.user_id, "exam.open", "exam", exam.id, before=before, after=_times(exam))
    return await commit(db, redis, await save(db, user, exam, check=True), affected)


async def close_exam(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID
) -> AuthoringExam:
    """Now: every attempt in progress is submitted as it is (UC-11 4a)."""
    now = now_utc()
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    _check_published(exam)
    if state_of(exam, now) != AuthoringExamState.ONGOING:
        raise ProblemError(409, "EXAM_NOT_OPEN", "Kỳ thi không đang mở")
    before = _times(exam)
    exam.close_at = now
    affected = await attempts.submit_due(db, exam, now)
    audit.record(db, user.user_id, "exam.close", "exam", exam.id, before=before, after=_times(exam))
    return await commit(db, redis, await save(db, user, exam), affected)


def _times(exam: Exam) -> dict[str, Any]:
    return {
        "openAt": exam.open_at.isoformat() if exam.open_at else None,
        "closeAt": exam.close_at.isoformat() if exam.close_at else None,
    }


async def archive_exam(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID
) -> AuthoringExam:
    """Out of the candidates' list; whoever took it keeps their result."""
    now = now_utc()
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    _check_published(exam)
    if state_of(exam, now) == AuthoringExamState.ONGOING:
        raise ProblemError(409, "EXAM_ALREADY_OPEN", "Kỳ thi đang mở")
    if await repository.is_final_exam(db, exam.id):
        raise ProblemError(409, "EXAM_IN_USE", "Kỳ thi đang là kỳ thi cuối khóa")
    affected = await attempts.submit_due(db, exam, now)
    exam.status = ExamStatus.ARCHIVED
    audit.record(db, user.user_id, "exam.archive", "exam", exam.id)
    return await commit(db, redis, await save(db, user, exam), affected)


async def unarchive_exam(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID
) -> AuthoringExam:
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    if exam.status != ExamStatus.ARCHIVED:
        raise ProblemError(409, "EXAM_NOT_ARCHIVED", "Kỳ thi chưa lưu trữ")
    exam.status = ExamStatus.PUBLISHED
    audit.record(db, user.user_id, "exam.unarchive", "exam", exam.id)
    exam.updated_at = (await db.scalars(select(func.clock_timestamp()))).one()
    await db.flush()
    # Not checked like a change (save): its closing time is usually past, and that is fine.
    return await commit(db, redis, await view_of(db, user, exam))


# ---------- The .seb file (step 2, 2a)


async def generate_seb(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID
) -> AuthoringExam:
    """Makes the file again, also in place of an uploaded one."""
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    _check_not_archived(exam)
    await _check_unlocked(db, exam)
    _generate_seb(exam, now_utc())
    return await commit(db, redis, await save(db, user, exam))


async def upload_seb(
    db: AsyncSession, redis: Redis, user: CurrentUser, exam_id: uuid.UUID, data: bytes
) -> AuthoringExam:
    exam = await managed(db, user, exam_id, lock=True, owner=True)
    _check_not_archived(exam)
    await _check_unlocked(db, exam)
    exam.seb_config_key = seb_config.key_of_file(data)
    exam.seb_config = data
    exam.seb_config_source = SebConfigSource.UPLOADED.value
    exam.seb_config_at = now_utc()
    return await commit(db, redis, await save(db, user, exam))


async def seb_file(db: AsyncSession, user: CurrentUser, exam_id: uuid.UUID) -> bytes:
    exam = await managed(db, user, exam_id)
    data: bytes | None = await db.scalar(select(Exam.seb_config).where(Exam.id == exam.id))
    if data is None:
        raise ProblemError(404, "NOT_FOUND", "Kỳ thi chưa có tệp .seb")
    return data
