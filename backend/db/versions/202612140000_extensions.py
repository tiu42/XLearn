"""PostgreSQL extensions.

pg_partman (10.5) is left out until a partitioned table needs it (Q-28):
the pgvector image used locally does not ship it.

Revision ID: 202612140000
Revises:
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612140000"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXTENSIONS = ("vector", "citext", "unaccent", "pg_trgm")


def upgrade() -> None:
    for ext in EXTENSIONS:
        op.execute(f"CREATE EXTENSION IF NOT EXISTS {ext}")


def downgrade() -> None:
    for ext in reversed(EXTENSIONS):
        op.execute(f"DROP EXTENSION IF EXISTS {ext}")
