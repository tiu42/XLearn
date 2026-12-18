"""content.resources and content.lessons.allow_seek_forward: what a video lesson plays (UC-05, 7.3).

A video lesson has exactly one MAIN_VIDEO resource. Attachments and links share the table
and come with UC-16.

allow_seek_forward (17/12/2026, replaces part of Q-22): the instructor may let learners skip
ahead in a video. It is false by default, as Q-22 had it; a finished lesson seeks freely
either way. Skipping ahead never counts as watching: the lesson still needs 90 % played.

Revision ID: 202612170001
Revises: 202612160003
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612170001"
down_revision: str | Sequence[str] | None = "202612160003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TYPE content.resource_kind AS ENUM ('MAIN_VIDEO', 'ATTACHMENT', 'LINK');

        CREATE TABLE content.resources (
            id uuid PRIMARY KEY,
            lesson_id uuid NOT NULL REFERENCES content.lessons (id),
            kind content.resource_kind NOT NULL,
            media_asset_id uuid REFERENCES content.media_assets (id),
            url varchar(1000),
            title varchar(250),
            position smallint NOT NULL DEFAULT 0,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_resources_file_or_link CHECK (
                (kind = 'LINK' AND url IS NOT NULL AND media_asset_id IS NULL)
                OR (kind <> 'LINK' AND media_asset_id IS NOT NULL AND url IS NULL)
            )
        );
        CREATE INDEX ix_resources_lesson_id ON content.resources (lesson_id);
        CREATE UNIQUE INDEX uq_resources_main_video ON content.resources (lesson_id)
            WHERE kind = 'MAIN_VIDEO';

        ALTER TABLE content.lessons
            ADD COLUMN allow_seek_forward boolean NOT NULL DEFAULT false;

        GRANT SELECT, INSERT, UPDATE ON content.resources TO xl_core;
        GRANT SELECT ON content.resources TO xl_ai, xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE content.lessons DROP COLUMN allow_seek_forward;
        DROP TABLE content.resources;
        DROP TYPE content.resource_kind;
        """
    )
