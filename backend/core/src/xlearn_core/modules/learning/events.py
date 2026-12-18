"""Learning events of text, slide and video lessons (UC-06 steps 3 and 5, UC-05 steps 3 and 8)
and the progress they lead to.

Every event sets a state or adds to a set, so a batch the client sends twice changes
nothing: a video part played twice counts once (video_progress.py). That is why there is
no learning_events log with a clientEventId check yet.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import CompletionRule, LessonType
from xlearn_core.common.db.models.learning import (
    EnrollmentStatus,
    LessonProgress,
    ProgressStatus,
)
from xlearn_core.common.lesson_access import OpenLesson, open_lesson
from xlearn_core.common.lesson_video import main_video
from xlearn_core.modules.learning import repository, video_progress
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
    LessonType.VIDEO: {LearningEventType.LESSON_OPEN, LearningEventType.VIDEO_PROGRESS},
}


async def record(
    db: AsyncSession, user_id: uuid.UUID, events: Sequence[LearningEvent]
) -> LearningEventResult:
    """Applies the events in order. One that is not allowed is reported and skipped: it must
    not hold back the rest of a queue the client kept while offline."""
    await repository.lock_enrollments(db, user_id, {e.lesson_id for e in events})
    rejected: list[RejectedEvent] = []
    skipped = 0  # events left out entirely
    statuses: dict[uuid.UUID, ProgressStatus] = {}
    for event in events:
        try:
            # Read again for each event: an earlier one may have opened this lesson.
            opened = await open_lesson(db, user_id, event.lesson_id)
            if event.type not in EVENTS_OF.get(opened.lesson.type, ()):
                raise ProblemError(409, "LESSON_TYPE_MISMATCH", "Sự kiện không thuộc loại bài này")
            status, refused = await _apply(db, opened, event)
        except ProblemError as problem:
            rejected.append(RejectedEvent(client_event_id=event.client_event_id, code=problem.code))
            skipped += 1
            continue
        if refused:  # applied in part
            rejected.append(RejectedEvent(client_event_id=event.client_event_id, code=refused))
        statuses[event.lesson_id] = status
    await db.commit()
    return LearningEventResult(
        accepted=len(events) - skipped,
        rejected=rejected,
        lessons=[LessonProgressOut(lesson_id=i, status=s) for i, s in statuses.items()],
    )


async def _apply(
    db: AsyncSession, opened: OpenLesson, event: LearningEvent
) -> tuple[ProgressStatus, str | None]:
    """The status of the lesson afterwards, and the code of a part that was left out."""
    slide_count = duration_ms = 0
    if event.type == LearningEventType.SLIDE_VIEW:
        slide_count = await repository.count_slides(db, opened.lesson.id)
        if slide_count == 0:
            raise ProblemError(404, "NOT_FOUND", "Bài học chưa có slide")
    elif event.type == LearningEventType.VIDEO_PROGRESS:
        video = await main_video(db, opened.lesson.id)
        if video is None or not video.duration_ms:
            raise ProblemError(404, "NOT_FOUND", "Bài học chưa có video")
        duration_ms = video.duration_ms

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
    refused: str | None = None
    if event.type == LearningEventType.VIDEO_PROGRESS:
        finished, refused = _apply_video(opened, progress, event, duration_ms)
    elif event.type == LearningEventType.TEXT_PROGRESS:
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
    return progress.status, refused


def _apply_video(
    opened: OpenLesson, progress: LessonProgress, event: LearningEvent, duration_ms: int
) -> tuple[bool, str | None]:
    """UC-05 3a: a finished lesson, or one whose instructor allows it, seeks freely."""
    free_seek = opened.lesson.allow_seek_forward or progress.status == ProgressStatus.COMPLETED
    known = [(r.lower or 0, r.upper or 0) for r in progress.watched_ranges or []]
    watched = video_progress.add_played(
        known,
        progress.max_position_ms or 0,
        ((r.from_ms, r.to_ms) for r in event.played or []),
        duration_ms=duration_ms,
        free_seek=free_seek,
    )
    progress.watched_ranges = [Range(start, end, bounds="[)") for start, end in watched.spans]
    progress.watched_ms = watched.watched_ms
    progress.max_position_ms = watched.furthest_ms
    position = min(event.position_ms or 0, duration_ms)
    progress.position_ms = position if free_seek else min(position, watched.furthest_ms)
    finished = video_progress.is_finished(watched.watched_ms, duration_ms)
    return finished, "SEEK_BLOCKED" if watched.blocked else None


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
