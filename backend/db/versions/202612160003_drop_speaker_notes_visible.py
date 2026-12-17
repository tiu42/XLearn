"""Drop content.slide_decks.speaker_notes_visible: learners never see speaker notes (Q-59).

The notes stay in content.slides for instructors and the voice of AI videos (UC-18).

Revision ID: 202612160003
Revises: 202612160002
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612160003"
down_revision: str | Sequence[str] | None = "202612160002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE content.slide_decks DROP COLUMN speaker_notes_visible")


def downgrade() -> None:
    op.execute(
        "ALTER TABLE content.slide_decks"
        " ADD COLUMN speaker_notes_visible boolean NOT NULL DEFAULT false"
    )
