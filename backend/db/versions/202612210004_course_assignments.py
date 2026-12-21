"""Assigning learners and changing instructors (UC-15 step 7, 21/12/2026).

- learning.course_assignments: what an instructor decided (7a). Groups (target GROUP and
  group_id) wait for core.user_groups (UC-22). enrollments.assignment_id gets its foreign key.
- ops.audit_logs: assigning and removing learners must leave a trace (UC-15). Not partitioned
  yet (NFR-SEC-08); applications may only add rows.
- xl_core may delete course_instructors rows, to change who teaches a course.

Revision ID: 202612210004
Revises: 202612210003
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612210004"
down_revision: str | Sequence[str] | None = "202612210003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TYPE learning.assignment_target AS ENUM ('USER', 'DEPARTMENT');

        CREATE TABLE learning.course_assignments (
            id uuid PRIMARY KEY,
            course_id uuid NOT NULL REFERENCES content.courses (id),
            target learning.assignment_target NOT NULL,
            user_id uuid REFERENCES core.users (id),
            department_id uuid REFERENCES core.departments (id),
            include_sub_departments boolean NOT NULL DEFAULT true,
            due_date date,
            is_active boolean NOT NULL DEFAULT true,
            assigned_by uuid NOT NULL REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            deactivated_at timestamptz,
            deactivated_by uuid REFERENCES core.users (id),
            CONSTRAINT ck_course_assignments_target CHECK (
                (target = 'USER' AND user_id IS NOT NULL AND department_id IS NULL)
                OR (target = 'DEPARTMENT' AND department_id IS NOT NULL AND user_id IS NULL)
            ),
            CONSTRAINT ck_course_assignments_active CHECK (is_active = (deactivated_at IS NULL))
        );
        CREATE INDEX ix_course_assignments_course_id_is_active
            ON learning.course_assignments (course_id, is_active);
        CREATE INDEX ix_course_assignments_department_id
            ON learning.course_assignments (department_id);

        ALTER TABLE learning.enrollments
            ADD CONSTRAINT fk_enrollments_assignment_id
            FOREIGN KEY (assignment_id) REFERENCES learning.course_assignments (id);

        CREATE TABLE ops.audit_logs (
            id uuid PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT now(),
            actor_user_id uuid REFERENCES core.users (id),
            action varchar(100) NOT NULL,
            entity_type varchar(50) NOT NULL,
            entity_id uuid,
            before jsonb,
            after jsonb
        );
        CREATE INDEX ix_audit_logs_actor_user_id_created_at
            ON ops.audit_logs (actor_user_id, created_at);
        CREATE INDEX ix_audit_logs_entity ON ops.audit_logs (entity_type, entity_id);

        GRANT SELECT, INSERT, UPDATE ON learning.course_assignments TO xl_core;
        GRANT SELECT ON learning.course_assignments TO xl_report;
        GRANT SELECT, INSERT ON ops.audit_logs TO xl_core;
        GRANT DELETE ON content.course_instructors TO xl_core;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        REVOKE DELETE ON content.course_instructors FROM xl_core;
        DROP TABLE ops.audit_logs;
        ALTER TABLE learning.enrollments DROP CONSTRAINT fk_enrollments_assignment_id;
        UPDATE learning.enrollments SET assignment_id = NULL;
        DROP TABLE learning.course_assignments;
        DROP TYPE learning.assignment_target;
        """
    )
