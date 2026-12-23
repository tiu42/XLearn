"""Captions of videos (UC-05, UC-16 2a; 7.x transcripts, transcript_cues).

- content.transcript_status: AUTO and EDITED as in 7.x (speech-to-text comes in Phase 3), plus
  UPLOADED for a WebVTT/SRT file given by the instructor.
- content.transcripts: one per video file and language (captions belong to the file, so a
  duplicated course shares them), with the name of the file it came from.
- content.transcript_cues: the lines, removed with their transcript.
- xl_ai may read both: Phase 3 indexes transcripts.

Revision ID: 202612230004
Revises: 202612230003
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612230004"
down_revision: str | Sequence[str] | None = "202612230003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TYPE content.transcript_status AS ENUM ('AUTO', 'EDITED', 'UPLOADED');
        CREATE TABLE content.transcripts (
            id uuid PRIMARY KEY,
            media_asset_id uuid NOT NULL REFERENCES content.media_assets (id),
            language varchar(10) NOT NULL DEFAULT 'vi',
            status content.transcript_status NOT NULL DEFAULT 'AUTO',
            version int NOT NULL DEFAULT 1,
            stt_provider varchar(50),
            source_filename varchar(300),
            created_by uuid REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_transcripts_media_language UNIQUE (media_asset_id, language)
        );
        CREATE TABLE content.transcript_cues (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            transcript_id uuid NOT NULL REFERENCES content.transcripts (id) ON DELETE CASCADE,
            start_ms int NOT NULL CHECK (start_ms >= 0),
            end_ms int NOT NULL,
            text text NOT NULL,
            CONSTRAINT ck_transcript_cues_span CHECK (end_ms > start_ms)
        );
        CREATE INDEX ix_transcript_cues_start ON content.transcript_cues (transcript_id, start_ms);
        GRANT SELECT, INSERT, UPDATE, DELETE ON content.transcripts TO xl_core;
        GRANT SELECT, INSERT, DELETE ON content.transcript_cues TO xl_core;
        GRANT USAGE ON SEQUENCE content.transcript_cues_id_seq TO xl_core;
        GRANT SELECT ON content.transcripts, content.transcript_cues TO xl_ai;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE content.transcript_cues;
        DROP TABLE content.transcripts;
        DROP TYPE content.transcript_status;
        """
    )
