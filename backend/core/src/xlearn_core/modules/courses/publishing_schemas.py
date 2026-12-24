"""Response models for publishing a course (UC-15 6a, openapi/paths/courses.yaml)."""

from __future__ import annotations

import uuid

from xlearn_core.common.db.models.content import LessonType
from xlearn_core.common.schemas import ApiModel
from xlearn_core.modules.courses.publish_changes import ChangeKind
from xlearn_core.modules.courses.publish_check import PublishIssueCode


class PublishIssue(ApiModel):
    code: PublishIssueCode
    # Null when it is about the course.
    lesson_id: uuid.UUID | None
    lesson_title: str | None
    lesson_type: LessonType | None
    processing_pct: int | None  # VIDEO_PROCESSING, SLIDES_PROCESSING
    # QUIZ_TOPIC_SHORT
    topic_name: str | None
    needed: int | None
    available: int | None


class PublishChange(ApiModel):
    kind: ChangeKind
    title: str
    lesson_id: uuid.UUID | None
    previous_title: str | None
    module_title: str | None
    previous_module_title: str | None
    # Names of what changed, of the course or of the lesson's settings.
    fields: list[str]
    learner_count: int | None


class PublishCheck(ApiModel):
    can_publish: bool
    issues: list[PublishIssue]
    # Of lessons that are not required: they stay as they are and do not block.
    skipped: list[PublishIssue]
    # For learners, of a course already published; empty for its first time.
    changes: list[PublishChange]
