"""Regrading a question (UC-20 6b) and revoking certificates.

- xl_core may move a drawn question to the question's current version (only that column: the
  paper stays fixed otherwise).
- learning.certificates.revoked_reason, next to 7.5's revoked_at / revoked_by.

Revision ID: 202612230006
Revises: 202612230005
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612230006"
down_revision: str | Sequence[str] | None = "202612230005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        GRANT UPDATE (question_version_id) ON exam.exam_attempt_questions TO xl_core;
        ALTER TABLE learning.certificates ADD COLUMN revoked_reason varchar(500);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE learning.certificates DROP COLUMN revoked_reason;
        REVOKE UPDATE (question_version_id) ON exam.exam_attempt_questions FROM xl_core;
        """
    )
