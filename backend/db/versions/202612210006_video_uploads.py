"""Uploading and replacing the video of a lesson (UC-16 2a, 21/12/2026).

content.lessons gets a draft of what a video lesson plays, like draft_revision_id for its text:
draft_video_id and draft_allow_seek_forward, null when there is nothing newer than what learners
have (the MAIN_VIDEO resource and allow_seek_forward). Publishing will copy them over.

content.media_assets gets what uploading and processing need:
- upload_id: the multipart upload in object storage, while UPLOADING.
- playback_key: the MP4 the Content Worker made; without one the original file is played.
- processing_pct, processing_attempts, processing_lease_until: the Content Worker takes jobs
  straight from this table (no outbox or Redis Streams yet). A job whose lease has run out is
  taken by another worker.
- failure_code: why the status is FAILED.

The role xl_ai may change only these processing columns.

Revision ID: 202612210006
Revises: 202612210005
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612210006"
down_revision: str | Sequence[str] | None = "202612210005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE content.media_assets
            ADD COLUMN upload_id varchar(500),
            ADD COLUMN playback_key varchar(500),
            ADD COLUMN processing_pct smallint NOT NULL DEFAULT 0,
            ADD COLUMN processing_attempts smallint NOT NULL DEFAULT 0,
            ADD COLUMN processing_lease_until timestamptz,
            ADD COLUMN failure_code varchar(50),
            ADD CONSTRAINT ck_media_assets_processing_pct
                CHECK (processing_pct BETWEEN 0 AND 100);

        ALTER TABLE content.lessons
            ADD COLUMN draft_video_id uuid REFERENCES content.media_assets (id),
            ADD COLUMN draft_allow_seek_forward boolean;
        CREATE INDEX ix_lessons_draft_video_id ON content.lessons (draft_video_id)
            WHERE draft_video_id IS NOT NULL;
        CREATE INDEX ix_resources_media_asset_id ON content.resources (media_asset_id);

        GRANT UPDATE (status, duration_ms, playback_key, upload_id, processing_pct,
                      processing_attempts, processing_lease_until, failure_code, updated_at)
            ON content.media_assets TO xl_ai;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        REVOKE UPDATE (status, duration_ms, playback_key, upload_id, processing_pct,
                       processing_attempts, processing_lease_until, failure_code, updated_at)
            ON content.media_assets FROM xl_ai;
        DROP INDEX content.ix_resources_media_asset_id;
        ALTER TABLE content.lessons
            DROP COLUMN draft_allow_seek_forward,
            DROP COLUMN draft_video_id;
        ALTER TABLE content.media_assets
            DROP CONSTRAINT ck_media_assets_processing_pct,
            DROP COLUMN failure_code,
            DROP COLUMN processing_lease_until,
            DROP COLUMN processing_attempts,
            DROP COLUMN processing_pct,
            DROP COLUMN playback_key,
            DROP COLUMN upload_id;
        """
    )
