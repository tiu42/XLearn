"""Cover image of an exam, asked for by the user (24/12/2026; not in 7.7): shown on the lists of
those who manage it. Null: the cover of its course, if any.

Revision ID: 202612240001
Revises: 202612230006
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612240001"
down_revision: str | Sequence[str] | None = "202612230006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE exam.exams
            ADD COLUMN cover_image_id uuid REFERENCES content.media_assets (id);
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE exam.exams DROP COLUMN cover_image_id;")
