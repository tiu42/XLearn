"""Managing the question bank (UC-19): the Core API may delete a topic nothing uses.

Revision ID: 202612220001
Revises: 202612210007
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612220001"
down_revision: str | Sequence[str] | None = "202612210007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        GRANT DELETE ON content.topics TO xl_core;
        CREATE INDEX ix_questions_course_id_created_at
            ON bank.questions (course_id, created_at DESC, id DESC);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX bank.ix_questions_course_id_created_at;
        REVOKE DELETE ON content.topics FROM xl_core;
        """
    )
