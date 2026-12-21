"""Editing chapters and lessons (UC-16, 21/12/2026).

content.modules and content.lessons get deleted_at, deleted_by: soft delete (UC-16 6a). A lesson
someone has studied is only archived. What is deleted is also ARCHIVED, like courses, so nothing
learners see needs another filter.

Revision ID: 202612210005
Revises: 202612210004
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612210005"
down_revision: str | Sequence[str] | None = "202612210004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("modules", "lessons"):
        op.execute(
            f"""
            ALTER TABLE content.{table}
                ADD COLUMN deleted_at timestamptz,
                ADD COLUMN deleted_by uuid REFERENCES core.users (id),
                ADD CONSTRAINT ck_{table}_deleted CHECK (
                    deleted_at IS NULL OR status = 'ARCHIVED'
                );
            """
        )


def downgrade() -> None:
    # Deleted chapters and lessons come back as archived ones.
    for table in ("modules", "lessons"):
        op.execute(
            f"""
            ALTER TABLE content.{table}
                DROP CONSTRAINT ck_{table}_deleted,
                DROP COLUMN deleted_by,
                DROP COLUMN deleted_at;
            """
        )
