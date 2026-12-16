"""content.media_assets, slide_decks, slides: what a slide lesson shows (UC-06, 7.3, Q-59).

Learners see every page as an image. ``layout`` and ``body`` exist only for slides the AI
wrote; a page of an uploaded file has its image, plain text and speaker notes.

Also adds the foreign key of content.courses.cover_image_id left out by 202612150001.
slide_decks.generation_job_id gets its own with ai.ai_generation_jobs.

Revision ID: 202612160002
Revises: 202612160001
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612160002"
down_revision: str | Sequence[str] | None = "202612160001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TYPE content.media_kind AS ENUM ('VIDEO', 'IMAGE', 'DOCUMENT');
        CREATE TYPE content.media_status AS ENUM ('UPLOADING', 'PROCESSING', 'READY', 'FAILED');
        CREATE TYPE content.slide_deck_status AS ENUM ('DRAFT', 'ACCEPTED', 'SUPERSEDED');
        CREATE TYPE content.slide_layout AS ENUM
            ('TITLE', 'BULLETS', 'TWO_COLUMN', 'IMAGE_CAPTION', 'QUOTE');

        CREATE TABLE content.media_assets (
            id uuid PRIMARY KEY,
            kind content.media_kind NOT NULL,
            storage_key varchar(500) NOT NULL,
            original_filename varchar(300),
            mime_type varchar(100) NOT NULL,
            size_bytes bigint NOT NULL,
            duration_ms int,
            status content.media_status NOT NULL DEFAULT 'UPLOADING',
            hls_manifest_key varchar(500),
            checksum_sha256 char(64),
            uploaded_by uuid NOT NULL REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_media_assets_storage_key UNIQUE (storage_key)
        );
        CREATE INDEX ix_media_assets_status ON content.media_assets (status);

        ALTER TABLE content.courses
            ADD CONSTRAINT fk_courses_cover_image_id
                FOREIGN KEY (cover_image_id) REFERENCES content.media_assets (id);

        CREATE TABLE content.slide_decks (
            id uuid PRIMARY KEY,
            lesson_id uuid NOT NULL REFERENCES content.lessons (id),
            version int NOT NULL,
            status content.slide_deck_status NOT NULL DEFAULT 'DRAFT',
            theme varchar(50) NOT NULL DEFAULT 'xlearn-default',
            ai_assisted boolean NOT NULL DEFAULT false,
            generation_job_id uuid,
            source_media_asset_id uuid REFERENCES content.media_assets (id),
            video_media_asset_id uuid REFERENCES content.media_assets (id),
            tts_voice varchar(50),
            speaker_notes_visible boolean NOT NULL DEFAULT false,
            created_by uuid NOT NULL REFERENCES core.users (id),
            accepted_by uuid REFERENCES core.users (id),
            accepted_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_slide_decks_lesson_id_version UNIQUE (lesson_id, version)
        );
        CREATE UNIQUE INDEX uq_slide_decks_accepted ON content.slide_decks (lesson_id)
            WHERE status = 'ACCEPTED';

        CREATE TABLE content.slides (
            id uuid PRIMARY KEY,
            deck_id uuid NOT NULL REFERENCES content.slide_decks (id),
            position smallint NOT NULL,
            layout content.slide_layout,
            title varchar(250),
            body jsonb,
            text_content text,
            speaker_notes text,
            source_refs jsonb,
            image_media_asset_id uuid REFERENCES content.media_assets (id),
            audio_media_asset_id uuid REFERENCES content.media_assets (id),
            audio_hash char(64),
            audio_duration_ms int,
            CONSTRAINT uq_slides_deck_id_position UNIQUE (deck_id, position),
            CONSTRAINT ck_slides_position CHECK (position >= 1),
            CONSTRAINT ck_slides_ai_or_uploaded CHECK (
                (layout IS NULL AND body IS NULL)
                OR (layout IS NOT NULL AND body IS NOT NULL AND title IS NOT NULL)
            )
        );

        GRANT SELECT, INSERT, UPDATE ON
            content.media_assets, content.slide_decks, content.slides TO xl_core;
        GRANT SELECT ON
            content.media_assets, content.slide_decks, content.slides TO xl_ai, xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE content.slides;
        DROP TABLE content.slide_decks;
        ALTER TABLE content.courses DROP CONSTRAINT fk_courses_cover_image_id;
        UPDATE content.courses SET cover_image_id = NULL;
        DROP TABLE content.media_assets;
        DROP TYPE content.slide_layout;
        DROP TYPE content.slide_deck_status;
        DROP TYPE content.media_status;
        DROP TYPE content.media_kind;
        """
    )
