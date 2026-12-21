"""Certificate holder name (UC-14, 21/12/2026).

holder_name keeps the learner's full name at issue time, like title keeps the course's or
exam's: the preview, the PDF and the verification page show it, and renaming the user later
does not change a certificate already given. Rows issued before this get today's name.

Revision ID: 202612210002
Revises: 202612210001
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612210002"
down_revision: str | Sequence[str] | None = "202612210001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE learning.certificates ADD COLUMN holder_name varchar(200);
        UPDATE learning.certificates c SET holder_name = u.full_name
            FROM core.users u WHERE u.id = c.user_id;
        ALTER TABLE learning.certificates ALTER COLUMN holder_name SET NOT NULL;
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE learning.certificates DROP COLUMN holder_name")
