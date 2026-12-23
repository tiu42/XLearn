"""Notifications of a user (7.x ops.notifications; Figma 318:15268, 377:22173).

dedupe_key (not in 7.x): set by jobs such as due-date reminders, unique per user, so a round
that runs twice sends once.

Revision ID: 202612230005
Revises: 202612230004
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612230005"
down_revision: str | Sequence[str] | None = "202612230004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE ops.notifications (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES core.users (id),
            type varchar(50) NOT NULL,
            title varchar(200) NOT NULL,
            body varchar(1000),
            link varchar(500),
            dedupe_key varchar(200),
            read_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_notifications_user ON ops.notifications (user_id, read_at, created_at);
        CREATE INDEX ix_notifications_user_newest
            ON ops.notifications (user_id, created_at DESC, id DESC);
        CREATE UNIQUE INDEX uq_notifications_dedupe ON ops.notifications (user_id, dedupe_key)
            WHERE dedupe_key IS NOT NULL;
        GRANT SELECT, INSERT, UPDATE ON ops.notifications TO xl_core;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE ops.notifications;")
