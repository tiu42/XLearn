"""core: users, organisation and sessions for UC-01 (7.2).

departments and job_titles come now because users has foreign keys to them;
user_imports, user_groups and their members come with UC-22.

login_events is partitioned by month (7.1). Until pg_partman manages the monthly
partitions (Q-28), rows go to a DEFAULT partition.

Grants follow the matrix in 9.9:
- xl_core: read/write.
- xl_ai: users(id, department_id, status) only, never password_hash.
- xl_report: read everything except users.password_hash and user_sessions.

Revision ID: 202612140002
Revises: 202612140001
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612140002"
down_revision: str | Sequence[str] | None = "202612140001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

USER_COLUMNS_FOR_REPORT = (
    "id, employee_code, email, full_name, department_id, manager_id, job_title_id, "
    "password_changed_at, must_change_password, status, source, disabled_at, disabled_reason, "
    "privacy_notice_accepted_at, last_login_at, created_at, updated_at"
)


def upgrade() -> None:
    op.execute(
        """
        CREATE TYPE core.user_status AS ENUM ('ACTIVE', 'DISABLED');
        CREATE TYPE core.user_source AS ENUM ('MANUAL', 'IMPORT');
        CREATE TYPE core.app_role AS ENUM ('INSTRUCTOR', 'ADMIN');
        CREATE TYPE core.login_result AS ENUM (
            'SUCCESS', 'WRONG_CREDENTIALS', 'LOCKED', 'DISABLED'
        );

        CREATE TABLE core.departments (
            id uuid PRIMARY KEY,
            code varchar(50) NOT NULL,
            name varchar(200) NOT NULL,
            parent_id uuid REFERENCES core.departments (id),
            head_user_id uuid,
            is_active boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_departments_code UNIQUE (code)
        );
        CREATE INDEX ix_departments_parent_id ON core.departments (parent_id);

        CREATE TABLE core.job_titles (
            id uuid PRIMARY KEY,
            code varchar(50) NOT NULL,
            name varchar(200) NOT NULL,
            is_active boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_job_titles_code UNIQUE (code)
        );

        CREATE TABLE core.users (
            id uuid PRIMARY KEY,
            employee_code varchar(30),
            email citext NOT NULL,
            full_name varchar(200) NOT NULL,
            department_id uuid REFERENCES core.departments (id),
            manager_id uuid REFERENCES core.users (id),
            job_title_id uuid REFERENCES core.job_titles (id),
            password_hash varchar(100) NOT NULL,
            password_changed_at timestamptz NOT NULL DEFAULT now(),
            must_change_password boolean NOT NULL DEFAULT true,
            status core.user_status NOT NULL DEFAULT 'ACTIVE',
            source core.user_source NOT NULL,
            disabled_at timestamptz,
            disabled_reason varchar(300),
            privacy_notice_accepted_at timestamptz,
            last_login_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_users_employee_code UNIQUE (employee_code),
            CONSTRAINT uq_users_email UNIQUE (email)
        );
        CREATE INDEX ix_users_department_id ON core.users (department_id);
        CREATE INDEX ix_users_job_title_id ON core.users (job_title_id);
        CREATE INDEX ix_users_status ON core.users (status);
        -- 4.8: accent-insensitive search for Admin.
        -- unaccent() is not IMMUTABLE, so it cannot be indexed directly; the search
        -- index is added with the UC-22 user list, through an immutable wrapper.
        CREATE INDEX ix_users_full_name_trgm ON core.users USING gin (full_name gin_trgm_ops);

        ALTER TABLE core.departments
            ADD CONSTRAINT fk_departments_head_user_id_users
            FOREIGN KEY (head_user_id) REFERENCES core.users (id);

        CREATE TABLE core.user_roles (
            user_id uuid NOT NULL REFERENCES core.users (id),
            role core.app_role NOT NULL,
            granted_by uuid NOT NULL REFERENCES core.users (id),
            granted_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT pk_user_roles PRIMARY KEY (user_id, role)
        );
        CREATE INDEX ix_user_roles_role ON core.user_roles (role);

        CREATE TABLE core.user_sessions (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES core.users (id),
            refresh_token_hash char(64) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            expires_at timestamptz NOT NULL,
            revoked_at timestamptz,
            revoked_reason varchar(100),
            -- Not in 7.2: keeps the "Ghi nhớ đăng nhập" choice across token rotation,
            -- so the refresh cookie stays persistent or session-only (decision 14/12/2026).
            remember_me boolean NOT NULL DEFAULT false,
            ip inet,
            user_agent varchar(500),
            CONSTRAINT uq_user_sessions_refresh_token_hash UNIQUE (refresh_token_hash)
        );
        CREATE INDEX ix_user_sessions_user_id ON core.user_sessions (user_id);
        CREATE INDEX ix_user_sessions_expires_at ON core.user_sessions (expires_at);

        CREATE TABLE core.login_events (
            id uuid NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            email citext NOT NULL,
            user_id uuid REFERENCES core.users (id),
            result core.login_result NOT NULL,
            ip inet,
            user_agent varchar(500),
            CONSTRAINT pk_login_events PRIMARY KEY (id, created_at)
        ) PARTITION BY RANGE (created_at);
        CREATE TABLE core.login_events_default PARTITION OF core.login_events DEFAULT;
        CREATE INDEX ix_login_events_email_created_at ON core.login_events (email, created_at);
        CREATE INDEX ix_login_events_user_id_created_at ON core.login_events (user_id, created_at);
        """
    )

    # --- Grants (9.9) ---
    op.execute(
        """
        GRANT USAGE ON TYPE core.user_status, core.user_source, core.app_role, core.login_result
            TO xl_core, xl_ai, xl_report;

        GRANT SELECT, INSERT, UPDATE ON
            core.departments, core.job_titles, core.users, core.user_roles,
            core.user_sessions, core.login_events
            TO xl_core;
        -- A role can be taken away (UC-22 4).
        GRANT DELETE ON core.user_roles TO xl_core;

        GRANT SELECT (id, department_id, status) ON core.users TO xl_ai;

        GRANT SELECT ON core.departments, core.job_titles, core.user_roles, core.login_events
            TO xl_report;
        """
    )
    op.execute(f"GRANT SELECT ({USER_COLUMNS_FOR_REPORT}) ON core.users TO xl_report")


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE core.login_events;
        DROP TABLE core.user_sessions;
        DROP TABLE core.user_roles;
        ALTER TABLE core.departments DROP CONSTRAINT fk_departments_head_user_id_users;
        DROP TABLE core.users;
        DROP TABLE core.job_titles;
        DROP TABLE core.departments;
        DROP TYPE core.login_result;
        DROP TYPE core.app_role;
        DROP TYPE core.user_source;
        DROP TYPE core.user_status;
        """
    )
