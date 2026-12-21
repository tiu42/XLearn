"""Course management (UC-15, 21/12/2026).

- content.courses.deleted_at, deleted_by: soft delete (UC-15 6c). Only courses nobody ever
  joined can be deleted, the others are archived. A deleted course is also ARCHIVED, so
  nothing learners see lists it.
- The code of a deleted course is free again: uq_courses_code covers the others only.
- xl_core may delete course_departments rows, to change who may join by themselves.

Revision ID: 202612210003
Revises: 202612210002
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612210003"
down_revision: str | Sequence[str] | None = "202612210002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE content.courses
            ADD COLUMN deleted_at timestamptz,
            ADD COLUMN deleted_by uuid REFERENCES core.users (id),
            ADD CONSTRAINT ck_courses_deleted CHECK (
                deleted_at IS NULL OR status = 'ARCHIVED'
            ),
            DROP CONSTRAINT uq_courses_code;
        CREATE UNIQUE INDEX uq_courses_code ON content.courses (code)
            WHERE deleted_at IS NULL;

        GRANT DELETE ON content.course_departments TO xl_core;
        """
    )


def downgrade() -> None:
    # Deleted courses come back as archived ones; their codes may have been given again.
    op.execute(
        """
        REVOKE DELETE ON content.course_departments FROM xl_core;
        DROP INDEX content.uq_courses_code;
        UPDATE content.courses SET code = 'X' || upper(right(replace(id::text, '-', ''), 16))
            WHERE deleted_at IS NOT NULL;
        ALTER TABLE content.courses
            DROP CONSTRAINT ck_courses_deleted,
            DROP COLUMN deleted_by,
            DROP COLUMN deleted_at,
            ADD CONSTRAINT uq_courses_code UNIQUE (code);
        """
    )
