"""Reviewing an exam attempt (UC-12), the way quizzes do it (UC-08).

- review_mode now defaults to NEVER (20/12/2026, replaces 7.7's AFTER_CLOSE): a learner sees
  only the score unless the instructor allows the review.
- review_show_correctness / review_show_answer / review_show_explanation, as on content.quizzes:
  what the review holds once it is allowed.

Revision ID: 202612200003
Revises: 202612200002
Create Date: 2026-12-20
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612200003"
down_revision: str | Sequence[str] | None = "202612200002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE exam.exams
            ALTER COLUMN review_mode SET DEFAULT 'NEVER',
            ADD COLUMN review_show_correctness boolean NOT NULL DEFAULT true,
            ADD COLUMN review_show_answer boolean NOT NULL DEFAULT true,
            ADD COLUMN review_show_explanation boolean NOT NULL DEFAULT true;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE exam.exams
            DROP COLUMN review_show_explanation,
            DROP COLUMN review_show_answer,
            DROP COLUMN review_show_correctness,
            ALTER COLUMN review_mode SET DEFAULT 'AFTER_CLOSE';
        """
    )
