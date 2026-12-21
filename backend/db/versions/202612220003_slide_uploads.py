"""Slides made from an uploaded file (UC-16 2d, 22/12/2026).

The Content Worker turns each page of a PDF or PPTX into an image and writes the pages of the
decks made from that file: xl_ai gets the right to add them, column by column, and nothing else.
The index is how a file finds its decks.

Revision ID: 202612220003
Revises: 202612220002
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612220003"
down_revision: str | Sequence[str] | None = "202612220002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX ix_slide_decks_source_media_asset_id
            ON content.slide_decks (source_media_asset_id)
            WHERE source_media_asset_id IS NOT NULL;

        GRANT INSERT (id, kind, storage_key, mime_type, size_bytes, status, uploaded_by)
            ON content.media_assets TO xl_ai;
        GRANT INSERT (id, deck_id, position, text_content, speaker_notes, image_media_asset_id)
            ON content.slides TO xl_ai;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        REVOKE INSERT (id, deck_id, position, text_content, speaker_notes, image_media_asset_id)
            ON content.slides FROM xl_ai;
        REVOKE INSERT (id, kind, storage_key, mime_type, size_bytes, status, uploaded_by)
            ON content.media_assets FROM xl_ai;
        DROP INDEX content.ix_slide_decks_source_media_asset_id;
        """
    )
