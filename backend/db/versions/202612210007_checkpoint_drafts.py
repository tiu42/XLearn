"""Editing the in-video questions of a lesson (UC-16 2b, 21/12/2026).

content.lessons.draft_checkpoints holds the whole list of checkpoints as edited, null when there
is nothing newer than what learners have (the ACTIVE rows of content.video_checkpoints), like
draft_video_id. A question written or changed there stays in the draft too: the question bank
gets it at the next publishing, as learners always get the current version of a question. The
shape is in common/draft_checkpoints.py.

Revision ID: 202612210007
Revises: 202612210006
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612210007"
down_revision: str | Sequence[str] | None = "202612210006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE content.lessons
            ADD COLUMN draft_checkpoints jsonb,
            ADD CONSTRAINT ck_lessons_draft_checkpoints
                CHECK (jsonb_typeof(draft_checkpoints) = 'array');
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE content.lessons DROP COLUMN draft_checkpoints;")
