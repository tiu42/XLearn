"""Every change to a published course waits for the next publishing (24/12/2026, UC-15 6b): the
chapters with the lessons' settings, the information of the course, and the files attached to it
and to its lessons. Null: nothing newer than what learners have.

Revision ID: 202612240002
Revises: 202612240001
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612240002"
down_revision: str | Sequence[str] | None = "202612240001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE content.courses
            ADD COLUMN draft_outline jsonb,
            ADD COLUMN draft_info jsonb;
        ALTER TABLE content.lessons ADD COLUMN draft_attachments jsonb;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE content.lessons DROP COLUMN draft_attachments;
        ALTER TABLE content.courses DROP COLUMN draft_info, DROP COLUMN draft_outline;
        """
    )
