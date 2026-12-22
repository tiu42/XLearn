"""Training managers (22/12/2026): the Instructor of 2.1 is split in two.

- core.app_role gets TRAINING_MANAGER: creates, deletes and archives courses and exams, invites
  the instructors who write them, assigns learners, publishes courses and exam results. The
  owner of a course (course_instructors.is_owner) is its training manager; the other rows are
  instructors invited to write its content.
- content.course_publish_requests: an instructor asks the owner to publish what changed. At most
  one PENDING per course; while it is pending the content of the course cannot change.
- exam.exam_instructors: who writes the paper of an exam without a course and grades it, with
  one owner. An exam of a course follows the course's instructors and owner.

Existing data stays valid: whoever owns a course or created an exam without a course becomes a
training manager, and is the owner of that exam.

Revision ID: 202612220006
Revises: 202612220005
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612220006"
down_revision: str | Sequence[str] | None = "202612220005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A new enum value cannot be used in the transaction that adds it.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE core.app_role ADD VALUE IF NOT EXISTS 'TRAINING_MANAGER'")
    op.execute(
        """
        CREATE TYPE content.publish_request_status AS ENUM (
            'PENDING', 'APPROVED', 'REJECTED', 'WITHDRAWN'
        );

        CREATE TABLE content.course_publish_requests (
            id uuid PRIMARY KEY,
            course_id uuid NOT NULL REFERENCES content.courses (id),
            requested_by uuid NOT NULL REFERENCES core.users (id),
            requested_at timestamptz NOT NULL DEFAULT now(),
            note varchar(1000),
            status content.publish_request_status NOT NULL DEFAULT 'PENDING',
            decided_by uuid REFERENCES core.users (id),
            decided_at timestamptz,
            decision_note varchar(1000),
            CONSTRAINT ck_course_publish_requests_decided
                CHECK ((status = 'PENDING') = (decided_at IS NULL))
        );
        CREATE UNIQUE INDEX uq_course_publish_requests_pending
            ON content.course_publish_requests (course_id) WHERE status = 'PENDING';
        CREATE INDEX ix_course_publish_requests_course_id_requested_at
            ON content.course_publish_requests (course_id, requested_at DESC);

        CREATE TABLE exam.exam_instructors (
            exam_id uuid NOT NULL REFERENCES exam.exams (id),
            user_id uuid NOT NULL REFERENCES core.users (id),
            is_owner boolean NOT NULL DEFAULT false,
            assigned_by uuid NOT NULL REFERENCES core.users (id),
            assigned_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT pk_exam_instructors PRIMARY KEY (exam_id, user_id)
        );
        CREATE INDEX ix_exam_instructors_user_id ON exam.exam_instructors (user_id);
        CREATE UNIQUE INDEX uq_exam_instructors_owner
            ON exam.exam_instructors (exam_id) WHERE is_owner;

        INSERT INTO exam.exam_instructors (exam_id, user_id, is_owner, assigned_by, assigned_at)
        SELECT id, created_by, true, created_by, created_at
        FROM exam.exams WHERE course_id IS NULL;

        INSERT INTO core.user_roles (user_id, role, granted_by)
        SELECT DISTINCT o.user_id, 'TRAINING_MANAGER'::core.app_role, o.user_id
        FROM (
            SELECT user_id FROM content.course_instructors WHERE is_owner
            UNION SELECT created_by FROM exam.exams WHERE course_id IS NULL
        ) o
        ON CONFLICT DO NOTHING;

        GRANT SELECT, INSERT, UPDATE ON content.course_publish_requests TO xl_core;
        GRANT SELECT ON content.course_publish_requests TO xl_report;
        GRANT SELECT, INSERT, UPDATE, DELETE ON exam.exam_instructors TO xl_core;
        GRANT SELECT ON exam.exam_instructors TO xl_report;
        """
    )


def downgrade() -> None:
    # The enum value stays: PostgreSQL cannot drop one. The roles given are taken back.
    op.execute(
        """
        DELETE FROM core.user_roles WHERE role = 'TRAINING_MANAGER';
        DROP TABLE exam.exam_instructors;
        DROP TABLE content.course_publish_requests;
        DROP TYPE content.publish_request_status;
        """
    )
