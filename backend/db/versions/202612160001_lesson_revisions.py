"""content.lesson_revisions: what a text lesson shows (UC-06, 7.3).

Also adds the two foreign keys of content.lessons left out by 202612150001. A revision
never changes after it is created, so xl_core may only stamp published_at.

``body`` is ProseMirror (Tiptap) JSON; every top-level block has a stable ``attrs.id``.

Revision ID: 202612160001
Revises: 202612150001
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612160001"
down_revision: str | Sequence[str] | None = "202612150001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE content.lesson_revisions (
            id uuid PRIMARY KEY,
            lesson_id uuid NOT NULL REFERENCES content.lessons (id),
            revision_no int NOT NULL,
            body jsonb,
            body_text text,
            ai_assisted boolean NOT NULL DEFAULT false,
            ai_char_ratio numeric(4, 3),
            source_annotations jsonb,
            created_by uuid NOT NULL REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            published_at timestamptz,
            CONSTRAINT uq_lesson_revisions_lesson_id_revision_no UNIQUE (lesson_id, revision_no)
        );

        ALTER TABLE content.lessons
            ADD CONSTRAINT fk_lessons_published_revision_id
                FOREIGN KEY (published_revision_id) REFERENCES content.lesson_revisions (id),
            ADD CONSTRAINT fk_lessons_draft_revision_id
                FOREIGN KEY (draft_revision_id) REFERENCES content.lesson_revisions (id);

        GRANT SELECT, INSERT, UPDATE (published_at) ON content.lesson_revisions TO xl_core;
        GRANT SELECT ON content.lesson_revisions TO xl_ai, xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE content.lessons
            DROP CONSTRAINT fk_lessons_draft_revision_id,
            DROP CONSTRAINT fk_lessons_published_revision_id;
        UPDATE content.lessons SET published_revision_id = NULL, draft_revision_id = NULL;
        DROP TABLE content.lesson_revisions;
        """
    )
