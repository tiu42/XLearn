"""Managing exams (UC-20, 22/12/2026).

- ``publish_on_submit``: results are published from the start instead of by hand.
- ``seb_config``: the .seb file given out, made by the server or uploaded; its Config Key stays
  in ``seb_config_key``. Kept as it was, so that the file and the key always belong together.
- xl_core may delete an exam: only drafts nobody ever took (checked by the Core API).

Revision ID: 202612220004
Revises: 202612220003
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612220004"
down_revision: str | Sequence[str] | None = "202612220003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE exam.exams
            ADD COLUMN publish_on_submit boolean NOT NULL DEFAULT false,
            ADD COLUMN seb_config bytea,
            ADD COLUMN seb_config_source varchar(10),
            ADD COLUMN seb_config_at timestamptz,
            ADD CONSTRAINT ck_exams_seb_config CHECK (
                (seb_config IS NULL AND seb_config_source IS NULL AND seb_config_at IS NULL)
                OR (seb_config IS NOT NULL AND seb_config_key IS NOT NULL
                    AND seb_config_at IS NOT NULL
                    AND seb_config_source IN ('GENERATED', 'UPLOADED'))
            );
        GRANT DELETE ON exam.exams TO xl_core;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        REVOKE DELETE ON exam.exams FROM xl_core;
        ALTER TABLE exam.exams
            DROP CONSTRAINT ck_exams_seb_config,
            DROP COLUMN seb_config_at,
            DROP COLUMN seb_config_source,
            DROP COLUMN seb_config,
            DROP COLUMN publish_on_submit;
        """
    )
