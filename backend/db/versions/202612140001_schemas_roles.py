"""Schemas and app roles, with schema-level access per the matrix in 9.9.

Seven schemas; `adaptive` (chapter 7) is left out while the Adaptive Engine is deferred
(12/12/2026).
Table privileges (SELECT/INSERT/UPDATE, column grants such as hiding
core.users.password_hash) are granted in the migration that creates each table.

Here only USAGE is granted. The rule that matters from day one:
xl_ai gets no privilege at all on schema `exam` (NFR-AI-08, ADR-003).

Revision ID: 202612140001
Revises: 202612140000
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612140001"
down_revision: str | Sequence[str] | None = "202612140000"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMAS = ("core", "content", "bank", "learning", "ai", "exam", "ops")
ROLES = ("xl_core", "xl_ai", "xl_report")

# Schemas each role may USAGE (9.9). xl_ai has no entry for `exam`.
USAGE: dict[str, tuple[str, ...]] = {
    "xl_core": SCHEMAS,
    "xl_ai": ("core", "content", "bank", "learning", "ai", "ops"),
    "xl_report": SCHEMAS,
}


def upgrade() -> None:
    # Roles are cluster-wide. Locally they are created by db/local/init with LOGIN;
    # elsewhere ops creates them. Create NOLOGIN placeholders if they are missing.
    for role in ROLES:
        op.execute(
            f"""
            DO $$ BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                CREATE ROLE {role} NOLOGIN;
              END IF;
            END $$
            """
        )

    for schema in SCHEMAS:
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        op.execute(f"REVOKE ALL ON SCHEMA {schema} FROM PUBLIC")

    for role, schemas in USAGE.items():
        for schema in schemas:
            op.execute(f"GRANT USAGE ON SCHEMA {schema} TO {role}")

    # Explicit, even though nothing was granted: exam is closed to AI.
    op.execute("REVOKE ALL ON SCHEMA exam FROM xl_ai")


def downgrade() -> None:
    # RESTRICT: fails if a later migration left tables behind. Roles are kept.
    for schema in reversed(SCHEMAS):
        op.execute(f"DROP SCHEMA IF EXISTS {schema} RESTRICT")
