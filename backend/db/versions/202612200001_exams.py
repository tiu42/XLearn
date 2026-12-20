"""Exams as learners list them (UC-09): schema exam (7.7) and courses.code.

Only what UC-09 reads, plus exam_questions and exam_rules for the question count:
exams, exam_questions, exam_rules, exam_assignees, exam_overrides, exam_attempts.
Left out until UC-11 / UC-20: exam_attempt_questions, exam_answers.

Decisions of 20/12/2026 that differ from 7.7:
- exam_status has no CLOSED: whether an exam is upcoming, ongoing or over follows open_at and
  close_at alone. Opening or closing it by hand (UC-20) writes now() into them. open_at null:
  not scheduled yet, the instructor opens it by hand; close_at null: open until closed by hand.
- exam_assignees.group_id waits for core.user_groups (UC-22).
- content.courses.code (new, like Moodle's short name): upper-case letters, digits and "-",
  unique. Existing courses get K0001, K0002… The exam list shows it as the course's label.

xl_ai still has no privilege on schema exam (NFR-AI-08); nothing is granted to it here.

Revision ID: 202612200001
Revises: 202612180002
Create Date: 2026-12-20
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612200001"
down_revision: str | Sequence[str] | None = "202612180002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE content.courses ADD COLUMN code varchar(20);
        UPDATE content.courses c SET code = n.code
        FROM (
            SELECT id, 'K' || lpad(row_number() OVER (ORDER BY created_at, id)::text, 4, '0')
                AS code
            FROM content.courses
        ) n
        WHERE n.id = c.id;
        ALTER TABLE content.courses
            ALTER COLUMN code SET NOT NULL,
            ADD CONSTRAINT uq_courses_code UNIQUE (code),
            ADD CONSTRAINT ck_courses_code CHECK (code ~ '^[A-Z0-9][A-Z0-9-]{1,19}$');

        CREATE TYPE exam.exam_status AS ENUM ('DRAFT', 'PUBLISHED', 'ARCHIVED');
        CREATE TYPE exam.exam_grading_method AS ENUM ('HIGHEST', 'LAST');
        CREATE TYPE exam.review_mode AS ENUM ('IMMEDIATE', 'AFTER_CLOSE', 'NEVER');
        CREATE TYPE exam.exam_attempt_status AS ENUM (
            'IN_PROGRESS', 'SUBMITTED', 'PENDING_GRADING', 'GRADED'
        );

        CREATE TABLE exam.exams (
            id uuid PRIMARY KEY,
            course_id uuid REFERENCES content.courses (id),
            title varchar(250) NOT NULL,
            description text,
            status exam.exam_status NOT NULL DEFAULT 'DRAFT',
            open_at timestamptz,
            close_at timestamptz,
            duration_minutes smallint NOT NULL,
            max_attempts smallint NOT NULL DEFAULT 1,
            grading_method exam.exam_grading_method NOT NULL DEFAULT 'HIGHEST',
            pass_score_pct numeric(5, 2) NOT NULL,
            shuffle_questions boolean NOT NULL DEFAULT true,
            shuffle_options boolean NOT NULL DEFAULT true,
            review_mode exam.review_mode NOT NULL DEFAULT 'AFTER_CLOSE',
            results_published_at timestamptz,
            require_seb boolean NOT NULL DEFAULT false,
            seb_config_key char(64),
            seb_browser_exam_keys text[],
            seb_quit_url varchar(500),
            issues_certificate boolean NOT NULL DEFAULT false,
            created_by uuid NOT NULL REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            published_at timestamptz,
            CONSTRAINT ck_exams_window CHECK (close_at > open_at),
            CONSTRAINT ck_exams_duration CHECK (duration_minutes > 0),
            CONSTRAINT ck_exams_max_attempts CHECK (max_attempts > 0),
            CONSTRAINT ck_exams_pass_score CHECK (pass_score_pct BETWEEN 0 AND 100),
            CONSTRAINT ck_exams_published CHECK (status = 'DRAFT' OR published_at IS NOT NULL)
        );
        CREATE INDEX ix_exams_status_open_at ON exam.exams (status, open_at);
        CREATE INDEX ix_exams_course_id ON exam.exams (course_id);

        ALTER TABLE content.courses ADD CONSTRAINT fk_courses_final_exam_id
            FOREIGN KEY (final_exam_id) REFERENCES exam.exams (id);

        -- Fixed questions (UC-20 step 3).
        CREATE TABLE exam.exam_questions (
            exam_id uuid NOT NULL REFERENCES exam.exams (id),
            question_id uuid NOT NULL REFERENCES bank.questions (id),
            position smallint NOT NULL,
            points numeric(6, 2) NOT NULL DEFAULT 1,
            PRIMARY KEY (exam_id, question_id),
            CONSTRAINT uq_exam_questions_exam_id_position UNIQUE (exam_id, position)
                DEFERRABLE INITIALLY IMMEDIATE,
            CONSTRAINT ck_exam_questions_points CHECK (points >= 0)
        );

        -- N random questions of a topic and difficulty: fixed rules, nothing adaptive.
        CREATE TABLE exam.exam_rules (
            id uuid PRIMARY KEY,
            exam_id uuid NOT NULL REFERENCES exam.exams (id),
            topic_id uuid NOT NULL REFERENCES content.topics (id),
            difficulty bank.question_difficulty,
            question_count smallint NOT NULL,
            points_each numeric(6, 2) NOT NULL DEFAULT 1,
            CONSTRAINT ck_exam_rules_question_count CHECK (question_count > 0),
            CONSTRAINT ck_exam_rules_points_each CHECK (points_each >= 0)
        );
        CREATE INDEX ix_exam_rules_exam_id ON exam.exam_rules (exam_id);

        -- Candidates are the union of these rows (UC-20 step 4). A department includes the
        -- departments below it; a course means its ACTIVE and COMPLETED enrollments.
        CREATE TABLE exam.exam_assignees (
            id uuid PRIMARY KEY,
            exam_id uuid NOT NULL REFERENCES exam.exams (id),
            user_id uuid REFERENCES core.users (id),
            department_id uuid REFERENCES core.departments (id),
            course_id uuid REFERENCES content.courses (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_exam_assignees_one_target
                CHECK (num_nonnulls(user_id, department_id, course_id) = 1)
        );
        CREATE INDEX ix_exam_assignees_exam_id ON exam.exam_assignees (exam_id);
        CREATE INDEX ix_exam_assignees_user_id ON exam.exam_assignees (user_id);
        CREATE INDEX ix_exam_assignees_department_id ON exam.exam_assignees (department_id);
        CREATE INDEX ix_exam_assignees_course_id ON exam.exam_assignees (course_id);

        CREATE TABLE exam.exam_overrides (
            id uuid PRIMARY KEY,
            exam_id uuid NOT NULL REFERENCES exam.exams (id),
            user_id uuid NOT NULL REFERENCES core.users (id),
            extra_attempts smallint NOT NULL DEFAULT 0,
            extra_minutes smallint NOT NULL DEFAULT 0,
            reason varchar(300) NOT NULL,
            granted_by uuid NOT NULL REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_exam_overrides_exam_id_user_id UNIQUE (exam_id, user_id),
            CONSTRAINT ck_exam_overrides_extra CHECK (extra_attempts >= 0 AND extra_minutes >= 0)
        );

        CREATE TABLE exam.exam_attempts (
            id uuid PRIMARY KEY,
            exam_id uuid NOT NULL REFERENCES exam.exams (id),
            user_id uuid NOT NULL REFERENCES core.users (id),
            attempt_no smallint NOT NULL,
            status exam.exam_attempt_status NOT NULL DEFAULT 'IN_PROGRESS',
            started_at timestamptz NOT NULL DEFAULT now(),
            deadline_at timestamptz NOT NULL,
            submitted_at timestamptz,
            auto_submitted boolean NOT NULL DEFAULT false,
            score numeric(7, 2),
            max_score numeric(7, 2),
            passed boolean,
            seb_verified boolean NOT NULL DEFAULT false,
            client_ip inet,
            CONSTRAINT uq_exam_attempts_exam_id_user_id_attempt_no
                UNIQUE (exam_id, user_id, attempt_no),
            CONSTRAINT ck_exam_attempts_submitted CHECK (
                (status = 'IN_PROGRESS') = (submitted_at IS NULL)
            )
        );
        -- At most one attempt in progress per candidate and exam.
        CREATE UNIQUE INDEX uq_exam_attempts_in_progress ON exam.exam_attempts
            (exam_id, user_id) WHERE status = 'IN_PROGRESS';
        -- Source of the exam lock of the AI Gateway (NFR-AI-08).
        CREATE INDEX ix_exam_attempts_user_id_status ON exam.exam_attempts (user_id, status);

        GRANT SELECT, INSERT, UPDATE ON
            exam.exams, exam.exam_overrides, exam.exam_attempts TO xl_core;
        GRANT SELECT, INSERT, UPDATE, DELETE ON
            exam.exam_questions, exam.exam_rules, exam.exam_assignees TO xl_core;
        GRANT SELECT ON
            exam.exams, exam.exam_questions, exam.exam_rules, exam.exam_assignees,
            exam.exam_overrides, exam.exam_attempts
            TO xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE content.courses DROP CONSTRAINT fk_courses_final_exam_id;
        DROP TABLE exam.exam_attempts;
        DROP TABLE exam.exam_overrides;
        DROP TABLE exam.exam_assignees;
        DROP TABLE exam.exam_rules;
        DROP TABLE exam.exam_questions;
        DROP TABLE exam.exams;
        DROP TYPE exam.exam_attempt_status;
        DROP TYPE exam.review_mode;
        DROP TYPE exam.exam_grading_method;
        DROP TYPE exam.exam_status;
        ALTER TABLE content.courses DROP COLUMN code;
        """
    )
