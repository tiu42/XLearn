"""Moodle-style quizzes as learners take them (UC-08): topics, the question bank, quiz
settings and slots, attempts (7.3, 7.4, 7.5).

Only what UC-08 needs. Left out until their features come:
- bank.questions: needs_check, duplicate_of_id, generation_job_id, import_id, first_viewed_at,
  ai_edited, reviewed_by/at, reject_reason/note, embedding (UC-17 → UC-19);
  bank.question_tags, question_sources, question_stats, question_imports;
  content.lesson_topics.
- learning.question_attempts (one row per answered question, for UC-19 and UC-21): created with
  the in-video questions of UC-05 part B, filled from quiz_attempt_questions then.

Decisions of 18/12/2026 that differ from 7.5:
- Every quiz question is graded automatically: no PENDING_GRADING status, no manual_score,
  graded_by, graded_at. quiz_attempt_questions.auto_score is plain ``score``.
- quiz_attempts.missing_random_slots is ``missing_slots``: it also counts a fixed slot whose
  question is no longer APPROVED when the attempt starts.

Revision ID: 202612180001
Revises: 202612170001
Create Date: 2026-12-18
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612180001"
down_revision: str | Sequence[str] | None = "202612170001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        -- 7.3: topics of a course classify its questions (4.7).
        CREATE TABLE content.topics (
            id uuid PRIMARY KEY,
            course_id uuid NOT NULL REFERENCES content.courses (id),
            name varchar(200) NOT NULL,
            description text,
            position smallint NOT NULL DEFAULT 0,
            copied_from_id uuid REFERENCES content.topics (id),
            created_by uuid NOT NULL REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_topics_course_id_name UNIQUE (course_id, name)
        );

        -- 7.4: the question bank.
        CREATE TYPE bank.question_status AS ENUM ('DRAFT', 'APPROVED', 'REJECTED', 'RETIRED');
        CREATE TYPE bank.question_source AS ENUM ('MANUAL', 'AI', 'IMPORT');
        CREATE TYPE bank.question_usage AS ENUM ('PRACTICE', 'EXAM', 'BOTH');
        CREATE TYPE bank.question_type AS ENUM (
            'SINGLE', 'MULTI', 'TRUE_FALSE', 'FILL', 'SHORT_TEXT'
        );
        CREATE TYPE bank.question_difficulty AS ENUM ('EASY', 'MEDIUM', 'HARD');

        CREATE TABLE bank.questions (
            id uuid PRIMARY KEY,
            course_id uuid NOT NULL REFERENCES content.courses (id),
            current_version_id uuid,
            type bank.question_type NOT NULL,
            usage bank.question_usage NOT NULL DEFAULT 'PRACTICE',
            status bank.question_status NOT NULL DEFAULT 'DRAFT',
            source bank.question_source NOT NULL,
            difficulty bank.question_difficulty NOT NULL DEFAULT 'MEDIUM',
            created_by uuid REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            retired_at timestamptz
        );
        CREATE INDEX ix_questions_course_id_status_usage
            ON bank.questions (course_id, status, usage);
        CREATE INDEX ix_questions_course_id_difficulty ON bank.questions (course_id, difficulty);

        -- Never changes: an attempt points at the version it was given (UC-19 5a).
        CREATE TABLE bank.question_versions (
            id uuid PRIMARY KEY,
            question_id uuid NOT NULL REFERENCES bank.questions (id),
            version_no int NOT NULL,
            stem text NOT NULL,
            stem_rich jsonb,
            options jsonb,
            accepted_answers jsonb,
            explanation text,
            created_by uuid REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_question_versions_question_id_version_no UNIQUE (question_id, version_no)
        );
        ALTER TABLE bank.questions ADD CONSTRAINT fk_questions_current_version_id
            FOREIGN KEY (current_version_id) REFERENCES bank.question_versions (id);

        CREATE TABLE bank.question_topics (
            question_id uuid NOT NULL REFERENCES bank.questions (id),
            topic_id uuid NOT NULL REFERENCES content.topics (id),
            PRIMARY KEY (question_id, topic_id)
        );
        CREATE INDEX ix_question_topics_topic_id ON bank.question_topics (topic_id);

        -- 7.3: quiz settings and slots.
        CREATE TYPE content.quiz_grading_method AS ENUM ('HIGHEST', 'AVERAGE', 'FIRST', 'LAST');
        CREATE TYPE content.quiz_review_policy AS ENUM ('AFTER_SUBMIT', 'AFTER_CLOSE', 'NEVER');
        CREATE TYPE content.quiz_slot_kind AS ENUM ('QUESTION', 'RANDOM');

        CREATE TABLE content.quizzes (
            lesson_id uuid PRIMARY KEY REFERENCES content.lessons (id),
            opens_at timestamptz,
            closes_at timestamptz,
            time_limit_minutes smallint,
            max_attempts smallint,
            grading_method content.quiz_grading_method NOT NULL DEFAULT 'HIGHEST',
            pass_score numeric(7, 2) NOT NULL DEFAULT 0,
            shuffle_questions boolean NOT NULL DEFAULT false,
            shuffle_options boolean NOT NULL DEFAULT true,
            review_policy content.quiz_review_policy NOT NULL DEFAULT 'AFTER_SUBMIT',
            review_show_correctness boolean NOT NULL DEFAULT true,
            review_show_answer boolean NOT NULL DEFAULT true,
            review_show_explanation boolean NOT NULL DEFAULT true,
            updated_by uuid NOT NULL REFERENCES core.users (id),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_quizzes_window CHECK (closes_at > opens_at),
            CONSTRAINT ck_quizzes_pass_score CHECK (pass_score >= 0),
            CONSTRAINT ck_quizzes_time_limit CHECK (time_limit_minutes > 0),
            CONSTRAINT ck_quizzes_max_attempts CHECK (max_attempts > 0)
        );

        CREATE TABLE content.quiz_slots (
            id uuid PRIMARY KEY,
            lesson_id uuid NOT NULL REFERENCES content.quizzes (lesson_id),
            position smallint NOT NULL,
            kind content.quiz_slot_kind NOT NULL,
            question_id uuid REFERENCES bank.questions (id),
            topic_id uuid REFERENCES content.topics (id),
            points numeric(6, 2) NOT NULL DEFAULT 1,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_quiz_slots_lesson_id_position UNIQUE (lesson_id, position)
                DEFERRABLE INITIALLY IMMEDIATE,
            CONSTRAINT ck_quiz_slots_kind CHECK (
                (kind = 'QUESTION' AND question_id IS NOT NULL AND topic_id IS NULL)
                OR (kind = 'RANDOM' AND topic_id IS NOT NULL AND question_id IS NULL)
            ),
            CONSTRAINT ck_quiz_slots_points CHECK (points >= 0)
        );
        CREATE INDEX ix_quiz_slots_question_id ON content.quiz_slots (question_id);

        -- 7.5: attempts and the questions each one was given.
        CREATE TYPE learning.quiz_attempt_status AS ENUM ('IN_PROGRESS', 'SUBMITTED');

        CREATE TABLE learning.quiz_attempts (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES core.users (id),
            lesson_id uuid NOT NULL REFERENCES content.lessons (id),
            enrollment_id uuid NOT NULL REFERENCES learning.enrollments (id),
            attempt_no smallint NOT NULL,
            status learning.quiz_attempt_status NOT NULL DEFAULT 'IN_PROGRESS',
            started_at timestamptz NOT NULL DEFAULT now(),
            deadline_at timestamptz,
            submitted_at timestamptz,
            auto_submitted boolean NOT NULL DEFAULT false,
            score numeric(7, 2),
            max_score numeric(7, 2) NOT NULL,
            passed boolean,
            missing_slots smallint NOT NULL DEFAULT 0,
            CONSTRAINT uq_quiz_attempts_lesson_id_user_id_attempt_no
                UNIQUE (lesson_id, user_id, attempt_no),
            CONSTRAINT ck_quiz_attempts_submitted CHECK (
                (status = 'IN_PROGRESS') = (submitted_at IS NULL)
            )
        );
        -- At most one attempt in progress per learner and quiz (UC-08 1b).
        CREATE UNIQUE INDEX uq_quiz_attempts_in_progress ON learning.quiz_attempts
            (lesson_id, user_id) WHERE status = 'IN_PROGRESS';
        CREATE INDEX ix_quiz_attempts_status_deadline_at
            ON learning.quiz_attempts (status, deadline_at);

        CREATE TABLE learning.quiz_attempt_questions (
            attempt_id uuid NOT NULL REFERENCES learning.quiz_attempts (id),
            position smallint NOT NULL,
            slot_id uuid NOT NULL REFERENCES content.quiz_slots (id),
            question_id uuid NOT NULL REFERENCES bank.questions (id),
            question_version_id uuid NOT NULL REFERENCES bank.question_versions (id),
            points numeric(6, 2) NOT NULL,
            option_order jsonb,
            response jsonb,
            flagged boolean NOT NULL DEFAULT false,
            saved_at timestamptz,
            is_correct boolean,
            score numeric(6, 2),
            PRIMARY KEY (attempt_id, position),
            CONSTRAINT uq_quiz_attempt_questions_attempt_id_slot_id UNIQUE (attempt_id, slot_id)
        );

        GRANT SELECT, INSERT, UPDATE ON
            content.topics, content.quizzes, bank.questions TO xl_core;
        GRANT SELECT, INSERT, UPDATE, DELETE ON
            content.quiz_slots, bank.question_topics TO xl_core;
        GRANT SELECT, INSERT ON bank.question_versions TO xl_core;
        GRANT SELECT, INSERT, UPDATE ON
            learning.quiz_attempts, learning.quiz_attempt_questions TO xl_core;
        GRANT SELECT ON
            content.topics, content.quizzes, content.quiz_slots,
            bank.questions, bank.question_versions, bank.question_topics,
            learning.quiz_attempts, learning.quiz_attempt_questions
            TO xl_ai, xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE learning.quiz_attempt_questions;
        DROP TABLE learning.quiz_attempts;
        DROP TYPE learning.quiz_attempt_status;
        DROP TABLE content.quiz_slots;
        DROP TABLE content.quizzes;
        DROP TYPE content.quiz_slot_kind;
        DROP TYPE content.quiz_review_policy;
        DROP TYPE content.quiz_grading_method;
        DROP TABLE bank.question_topics;
        ALTER TABLE bank.questions DROP CONSTRAINT fk_questions_current_version_id;
        DROP TABLE bank.question_versions;
        DROP TABLE bank.questions;
        DROP TYPE bank.question_difficulty;
        DROP TYPE bank.question_type;
        DROP TYPE bank.question_usage;
        DROP TYPE bank.question_source;
        DROP TYPE bank.question_status;
        DROP TABLE content.topics;
        """
    )
