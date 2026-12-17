"""Learning events of text and slide lessons (UC-06 steps 3 and 5) and the progress they lead to.

Every event sets a state rather than adding to one, so a batch the client sends twice
changes nothing. The learning_events log, with its clientEventId check, comes with video
(UC-05), where a repeated event would count watch time twice.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import CompletionRule, LessonType
from xlearn_core.common.db.models.learning import (
    EnrollmentStatus,
    LessonProgress,
    ProgressStatus,
)
from xlearn_core.common.lesson_access import OpenLesson, open_lesson
from xlearn_core.modules.learning import repository
from xlearn_core.modules.learning.schemas import (
    LearningEvent,
    LearningEventResult,
    LearningEventType,
    LessonProgressOut,
    RejectedEvent,
)
from xlearn_shared.problem import ProblemError

# The lesson types that have content so far, and what can happen in each.
EVENTS_OF = {
    LessonType.TEXT: {
        LearningEventType.LESSON_OPEN,
        LearningEventType.TEXT_PROGRESS,
        LearningEventType.TEXT_SCROLL_END,
    },
    LessonType.SLIDES: {LearningEventType.LESSON_OPEN, LearningEventType.SLIDE_VIEW},
}


async def record(
    db: AsyncSession, user_id: uuid.UUID, events: Sequence[LearningEvent]
) -> LearningEventResult:
    """Applies the events in order. One that is not allowed is reported and skipped: it must
    not hold back the rest of a queue the client kept while offline."""
    await repository.lock_enrollments(db, user_id, {e.lesson_id for e in events})
    rejected: list[RejectedEvent] = []
    statuses: dict[uuid.UUID, ProgressStatus] = {}
    for event in events:
        try:
            # Read again for each event: an earlier one may have opened this lesson.
            opened = await open_lesson(db, user_id, event.lesson_id)
            if event.type not in EVENTS_OF.get(opened.lesson.type, ()):
                raise ProblemError(409, "LESSON_TYPE_MISMATCH", "Sự kiện không thuộc loại bài này")
            status = await _apply(db, opened, event)
        except ProblemError as problem:
            rejected.append(RejectedEvent(client_event_id=event.client_event_id, code=problem.code))
            continue
        statuses[event.lesson_id] = status
    await db.commit()
    return LearningEventResult(
        accepted=len(events) - len(rejected),
        rejected=rejected,
        lessons=[LessonProgressOut(lesson_id=i, status=s) for i, s in statuses.items()],
    )


async def _apply(db: AsyncSession, opened: OpenLesson, event: LearningEvent) -> ProgressStatus:
    slide_count = 0
    if event.type == LearningEventType.SLIDE_VIEW:
        slide_count = await repository.count_slides(db, opened.lesson.id)
        if slide_count == 0:
            raise ProblemError(404, "NOT_FOUND", "Bài học chưa có slide")

    now = datetime.now(UTC)
    enrollment, progress = opened.enrollment, opened.progress
    if progress is None:
        progress = LessonProgress(
            user_id=enrollment.user_id,
            lesson_id=opened.lesson.id,
            enrollment_id=enrollment.id,
            status=ProgressStatus.IN_PROGRESS,
        )
        db.add(progress)
    elif progress.status == ProgressStatus.NOT_STARTED:
        progress.status = ProgressStatus.IN_PROGRESS

    enrollment.last_lesson_id = opened.lesson.id
    enrollment.last_accessed_at = now
    finished = event.type == LearningEventType.TEXT_SCROLL_END
    if event.type == LearningEventType.TEXT_PROGRESS:
        progress.position_ms = event.block_index
    elif event.type == LearningEventType.SLIDE_VIEW and event.slide_no is not None:
        # Slides turn one at a time, so reaching the last one means all were seen.
        progress.position_ms = min(event.slide_no, slide_count)
        finished = event.slide_no >= slide_count
    if finished and progress.status != ProgressStatus.COMPLETED:
        progress.status = ProgressStatus.COMPLETED
        progress.completed_at = now
        await db.flush()
        await _update_course_progress(db, opened, now)
    await db.flush()
    return progress.status


async def _update_course_progress(db: AsyncSession, opened: OpenLesson, now: datetime) -> None:
    """A finished course stays finished, whatever is added to it later. Certificates are
    issued here once UC-13 exists."""
    enrollment = opened.enrollment
    if enrollment.status == EnrollmentStatus.COMPLETED:
        return
    done, total = await repository.count_for_completion(db, enrollment)
    enrollment.progress_pct = round(Decimal(100 * done) / total, 2)
    if done == total and opened.course.completion_rule == CompletionRule.ALL_LESSONS:
        enrollment.status = EnrollmentStatus.COMPLETED
        enrollment.completed_at = now
