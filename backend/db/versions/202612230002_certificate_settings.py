"""The company-wide certificate layout (UC-22 step 6, 7.3 certificate_settings, D-14).

- learning.certificate_settings: every save adds a row (history, as D-11); exactly one is
  active. company_name is Figma's "Tên công ty" (7.3 has no column for it); footer_text is left
  out, no screen shows it. The layout itself stays fixed in code.
- learning.certificates.settings_id: the version active when the certificate was issued; null
  for certificates issued before any layout existed (they show the active one).

Revision ID: 202612230002
Revises: 202612230001
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612230002"
down_revision: str | Sequence[str] | None = "202612230001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE learning.certificate_settings (
            id uuid PRIMARY KEY,
            company_name varchar(200),
            signer_name varchar(200),
            signer_title varchar(200),
            logo_image_id uuid REFERENCES content.media_assets (id),
            signature_image_id uuid REFERENCES content.media_assets (id),
            is_active boolean NOT NULL DEFAULT true,
            created_by uuid NOT NULL REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE UNIQUE INDEX uq_certificate_settings_active
            ON learning.certificate_settings (is_active) WHERE is_active;

        ALTER TABLE learning.certificates
            ADD COLUMN settings_id uuid REFERENCES learning.certificate_settings (id);

        GRANT SELECT, INSERT, UPDATE ON learning.certificate_settings TO xl_core;
        GRANT SELECT ON learning.certificate_settings TO xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE learning.certificates DROP COLUMN settings_id;
        DROP TABLE learning.certificate_settings;
        """
    )
