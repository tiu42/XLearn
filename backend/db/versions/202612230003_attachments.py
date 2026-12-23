"""Attachments of courses and lessons (UC-06 2a, UC-16 step 2, Figma 318:17999 "Tài liệu").

- content.media_kind gets ATTACHMENT: a file learners download, never processed (the Content
  Worker takes VIDEO and DOCUMENT only).
- content.resources: lesson_id becomes nullable and course_id is added, exactly one of them; a
  course only has ATTACHMENT rows. Saving a list replaces its rows, so xl_core may delete them
  (the files stay).

Revision ID: 202612230003
Revises: 202612230002
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612230003"
down_revision: str | Sequence[str] | None = "202612230002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE content.media_kind ADD VALUE IF NOT EXISTS 'ATTACHMENT'")
    op.execute(
        """
        ALTER TABLE content.resources
            ALTER COLUMN lesson_id DROP NOT NULL,
            ADD COLUMN course_id uuid REFERENCES content.courses (id),
            ADD CONSTRAINT ck_resources_owner CHECK (
                (lesson_id IS NOT NULL AND course_id IS NULL)
                OR (course_id IS NOT NULL AND lesson_id IS NULL AND kind = 'ATTACHMENT')
            );
        CREATE INDEX ix_resources_course_id ON content.resources (course_id)
            WHERE course_id IS NOT NULL;
        GRANT DELETE ON content.resources TO xl_core;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        REVOKE DELETE ON content.resources FROM xl_core;
        DELETE FROM content.resources WHERE course_id IS NOT NULL;
        DROP INDEX content.ix_resources_course_id;
        ALTER TABLE content.resources
            DROP CONSTRAINT ck_resources_owner,
            DROP COLUMN course_id,
            ALTER COLUMN lesson_id SET NOT NULL;
        """
    )
    # The ATTACHMENT value of content.media_kind stays: PostgreSQL cannot drop an enum value.
