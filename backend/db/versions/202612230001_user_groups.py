"""User groups (UC-22 step 5, 5a): static groups with stored members, dynamic groups whose
members are computed from criteria when read.

- core.user_groups: name unique (case-insensitive) among groups not deleted; deleting is soft,
  as assignments and exam candidates keep naming the group; criteria only for DYNAMIC:
  {departmentIds[], includeSubDepartments, jobTitleIds[]}.
- core.user_group_members: members of STATIC groups.
- learning.assignment_target gets GROUP and learning.course_assignments.group_id (UC-15: a
  group assigned to a course is remembered, and a group in use cannot be deleted, 5c).
- exam.exam_assignees.group_id (UC-20: candidates by group); the one-target CHECK now counts it.

Revision ID: 202612230001
Revises: 202612220006
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612230001"
down_revision: str | Sequence[str] | None = "202612220006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE learning.assignment_target ADD VALUE IF NOT EXISTS 'GROUP'")
    op.execute(
        """
        CREATE TYPE core.user_group_type AS ENUM ('STATIC', 'DYNAMIC');

        CREATE TABLE core.user_groups (
            id uuid PRIMARY KEY,
            name varchar(200) NOT NULL,
            description varchar(500),
            type core.user_group_type NOT NULL,
            criteria jsonb,
            created_by uuid NOT NULL REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            -- Soft delete: course assignments and exam candidates keep naming the group.
            deleted_at timestamptz,
            deleted_by uuid REFERENCES core.users (id),
            CONSTRAINT ck_user_groups_criteria
                CHECK ((type = 'DYNAMIC') = (criteria IS NOT NULL))
        );
        CREATE UNIQUE INDEX uq_user_groups_name ON core.user_groups (lower(name))
            WHERE deleted_at IS NULL;

        CREATE TABLE core.user_group_members (
            group_id uuid NOT NULL REFERENCES core.user_groups (id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES core.users (id),
            added_by uuid NOT NULL REFERENCES core.users (id),
            added_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT pk_user_group_members PRIMARY KEY (group_id, user_id)
        );
        CREATE INDEX ix_user_group_members_user_id ON core.user_group_members (user_id);

        ALTER TABLE learning.course_assignments
            ADD COLUMN group_id uuid REFERENCES core.user_groups (id);
        CREATE INDEX ix_course_assignments_group_id
            ON learning.course_assignments (group_id) WHERE group_id IS NOT NULL;
        ALTER TABLE learning.course_assignments DROP CONSTRAINT ck_course_assignments_target;
        ALTER TABLE learning.course_assignments ADD CONSTRAINT ck_course_assignments_target CHECK (
            (target = 'USER' AND user_id IS NOT NULL AND department_id IS NULL
                AND group_id IS NULL)
            OR (target = 'DEPARTMENT' AND department_id IS NOT NULL AND user_id IS NULL
                AND group_id IS NULL)
            OR (target = 'GROUP' AND group_id IS NOT NULL AND user_id IS NULL
                AND department_id IS NULL)
        );

        ALTER TABLE exam.exam_assignees ADD COLUMN group_id uuid REFERENCES core.user_groups (id);
        ALTER TABLE exam.exam_assignees DROP CONSTRAINT ck_exam_assignees_one_target;
        ALTER TABLE exam.exam_assignees ADD CONSTRAINT ck_exam_assignees_one_target
            CHECK (num_nonnulls(user_id, department_id, course_id, group_id) = 1);
        CREATE INDEX ix_exam_assignees_group_id
            ON exam.exam_assignees (group_id) WHERE group_id IS NOT NULL;

        GRANT USAGE ON TYPE core.user_group_type TO xl_core, xl_report;
        GRANT SELECT, INSERT, UPDATE ON core.user_groups TO xl_core;
        GRANT SELECT, INSERT, DELETE ON core.user_group_members
            TO xl_core;
        GRANT SELECT ON core.user_groups, core.user_group_members TO xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX exam.ix_exam_assignees_group_id;
        DELETE FROM exam.exam_assignees WHERE group_id IS NOT NULL;
        ALTER TABLE exam.exam_assignees DROP CONSTRAINT ck_exam_assignees_one_target;
        ALTER TABLE exam.exam_assignees ADD CONSTRAINT ck_exam_assignees_one_target
            CHECK (num_nonnulls(user_id, department_id, course_id) = 1);
        ALTER TABLE exam.exam_assignees DROP COLUMN group_id;

        UPDATE learning.enrollments SET assignment_id = NULL WHERE assignment_id IN (
            SELECT id FROM learning.course_assignments WHERE group_id IS NOT NULL
        );
        DELETE FROM learning.course_assignments WHERE group_id IS NOT NULL;
        ALTER TABLE learning.course_assignments DROP CONSTRAINT ck_course_assignments_target;
        ALTER TABLE learning.course_assignments DROP COLUMN group_id;
        ALTER TABLE learning.course_assignments ADD CONSTRAINT ck_course_assignments_target CHECK (
            (target = 'USER' AND user_id IS NOT NULL AND department_id IS NULL)
            OR (target = 'DEPARTMENT' AND department_id IS NOT NULL AND user_id IS NULL)
        );

        DROP TABLE core.user_group_members;
        DROP TABLE core.user_groups;
        DROP TYPE core.user_group_type;
        """
    )
    # PostgreSQL cannot drop an enum value; GROUP stays in learning.assignment_target, unused.
