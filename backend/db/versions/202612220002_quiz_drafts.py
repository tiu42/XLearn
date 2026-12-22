"""Editing quizzes (UC-16 step 3, 22/12/2026).

content.lessons.draft_quiz holds the settings and questions of a quiz as edited, null when there
is nothing newer than what learners have (content.quizzes and quiz_slots), like
draft_checkpoints. The shape is in common/draft_quiz.py.

Revision ID: 202612220002
Revises: 202612220001
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612220002"
down_revision: str | Sequence[str] | None = "202612220001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE content.lessons
            ADD COLUMN draft_quiz jsonb,
            ADD CONSTRAINT ck_lessons_draft_quiz CHECK (jsonb_typeof(draft_quiz) = 'object');
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE content.lessons DROP COLUMN draft_quiz;")
