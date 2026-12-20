"""In-video questions (UC-05 part B): content.video_checkpoints and learning.question_attempts
(7.3, 7.5).

Decisions of 18/12/2026 that differ from 7.3 / 7.5:
- video_checkpoints.allow_skip (default true) replaces the planned lessons.allow_skip_checkpoint:
  the instructor decides per checkpoint whether its question may be skipped. A checkpoint that
  may not be skipped also stops a seek past it (when the lesson allows seeking ahead) and asks.
  It is never a condition to finish the lesson.
- question_attempts is a plain table with PK id, not partitioned by month: a partitioned table
  cannot hold the partial UNIQUE (user_id, checkpoint_id) that keeps only the first answer of
  a checkpoint, since every unique index there must include created_at. Partitioning can come
  later in a migration of its own, if the volume ever needs it.
- question_attempts.response holds {selectedKeys, optionIds}: the keys as the learner saw them
  and the option ids they stand for, as options are shuffled (per learner for checkpoints, per
  attempt for quizzes).
- Quiz answers are copied in when an attempt is submitted (D-19); submitted attempts so far
  are copied here.

Revision ID: 202612180002
Revises: 202612180001
Create Date: 2026-12-18
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612180002"
down_revision: str | Sequence[str] | None = "202612180001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TYPE content.checkpoint_status AS ENUM ('ACTIVE', 'REMOVED');

        CREATE TABLE content.video_checkpoints (
            id uuid PRIMARY KEY,
            lesson_id uuid NOT NULL REFERENCES content.lessons (id),
            at_ms int NOT NULL,
            question_id uuid NOT NULL REFERENCES bank.questions (id),
            show_explanation boolean NOT NULL DEFAULT true,
            allow_skip boolean NOT NULL DEFAULT true,
            status content.checkpoint_status NOT NULL DEFAULT 'ACTIVE',
            created_by uuid NOT NULL REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_video_checkpoints_at_ms CHECK (at_ms >= 0)
        );
        CREATE INDEX ix_video_checkpoints_lesson_id_status_at_ms
            ON content.video_checkpoints (lesson_id, status, at_ms);
        CREATE INDEX ix_video_checkpoints_question_id ON content.video_checkpoints (question_id);

        CREATE TYPE learning.attempt_source AS ENUM ('IN_VIDEO', 'QUIZ');
        CREATE TYPE learning.attempt_outcome AS ENUM ('ANSWERED', 'SKIPPED');

        CREATE TABLE learning.question_attempts (
            id uuid PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT now(),
            user_id uuid NOT NULL REFERENCES core.users (id),
            question_id uuid NOT NULL REFERENCES bank.questions (id),
            question_version_id uuid NOT NULL REFERENCES bank.question_versions (id),
            source learning.attempt_source NOT NULL,
            outcome learning.attempt_outcome NOT NULL,
            lesson_id uuid NOT NULL REFERENCES content.lessons (id),
            checkpoint_id uuid REFERENCES content.video_checkpoints (id),
            quiz_attempt_id uuid REFERENCES learning.quiz_attempts (id),
            response jsonb,
            is_correct boolean,
            response_time_ms int,
            CONSTRAINT ck_question_attempts_source CHECK (
                (source = 'IN_VIDEO' AND checkpoint_id IS NOT NULL AND quiz_attempt_id IS NULL)
                OR (source = 'QUIZ' AND quiz_attempt_id IS NOT NULL AND checkpoint_id IS NULL)
            ),
            CONSTRAINT ck_question_attempts_skipped CHECK (
                outcome = 'ANSWERED' OR (source = 'IN_VIDEO' AND is_correct IS NULL)
            ),
            CONSTRAINT ck_question_attempts_response_time CHECK (response_time_ms >= 0)
        );
        -- UC-05: only the first answer of a checkpoint counts.
        CREATE UNIQUE INDEX uq_question_attempts_user_id_checkpoint_id
            ON learning.question_attempts (user_id, checkpoint_id) WHERE source = 'IN_VIDEO';
        CREATE INDEX ix_question_attempts_user_id_lesson_id
            ON learning.question_attempts (user_id, lesson_id);
        CREATE INDEX ix_question_attempts_question_id_created_at
            ON learning.question_attempts (question_id, created_at);
        CREATE INDEX ix_question_attempts_quiz_attempt_id
            ON learning.question_attempts (quiz_attempt_id);

        -- D-19: the quiz answers submitted so far.
        INSERT INTO learning.question_attempts (
            id, created_at, user_id, question_id, question_version_id, source, outcome,
            lesson_id, quiz_attempt_id, response, is_correct
        )
        SELECT
            gen_random_uuid(), a.submitted_at, a.user_id, q.question_id, q.question_version_id,
            'QUIZ', 'ANSWERED', a.lesson_id, a.id,
            CASE
                WHEN q.response ? 'selectedKeys' THEN jsonb_build_object(
                    'selectedKeys', q.response -> 'selectedKeys',
                    'optionIds', (
                        SELECT coalesce(jsonb_agg(q.option_order -> (ascii(k #>> '{}') - 65)),
                                        '[]'::jsonb)
                        FROM jsonb_array_elements(q.response -> 'selectedKeys') AS k
                    )
                )
                ELSE q.response
            END,
            coalesce(q.is_correct, false)
        FROM learning.quiz_attempts a
        JOIN learning.quiz_attempt_questions q ON q.attempt_id = a.id
        WHERE a.status = 'SUBMITTED';

        GRANT SELECT, INSERT, UPDATE ON content.video_checkpoints TO xl_core;
        GRANT SELECT, INSERT ON learning.question_attempts TO xl_core;
        GRANT SELECT ON content.video_checkpoints, learning.question_attempts
            TO xl_ai, xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE learning.question_attempts;
        DROP TYPE learning.attempt_outcome;
        DROP TYPE learning.attempt_source;
        DROP TABLE content.video_checkpoints;
        DROP TYPE content.checkpoint_status;
        """
    )
