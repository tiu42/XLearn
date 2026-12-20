"""Taking an exam (UC-11): the paper of each attempt and the candidate's answers (7.7).

- exam_attempt_questions: the questions an attempt was given, fixed when it starts (the version
  of each question, its points and the order of its options).
- exam_answers: one row per question once the candidate answers or flags it; on submit every
  question gets one, with its automatic score. A SHORT_TEXT answer that matches no accepted
  answer keeps is_correct and auto_score null until the instructor grades it (UC-20).

Answers to exam questions are not copied into learning.question_attempts (D-19 is for quizzes
and in-video questions): they stay in schema exam, which xl_ai cannot read (NFR-AI-08).

Revision ID: 202612200002
Revises: 202612200001
Create Date: 2026-12-20
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612200002"
down_revision: str | Sequence[str] | None = "202612200001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE exam.exam_attempt_questions (
            attempt_id uuid NOT NULL REFERENCES exam.exam_attempts (id),
            position smallint NOT NULL,
            question_id uuid NOT NULL REFERENCES bank.questions (id),
            question_version_id uuid NOT NULL REFERENCES bank.question_versions (id),
            points numeric(6, 2) NOT NULL,
            option_order jsonb,
            PRIMARY KEY (attempt_id, position),
            CONSTRAINT uq_exam_attempt_questions_attempt_id_question_id
                UNIQUE (attempt_id, question_id),
            CONSTRAINT ck_exam_attempt_questions_position CHECK (position > 0),
            CONSTRAINT ck_exam_attempt_questions_points CHECK (points >= 0)
        );

        CREATE TABLE exam.exam_answers (
            attempt_id uuid NOT NULL,
            position smallint NOT NULL,
            response jsonb,
            flagged boolean NOT NULL DEFAULT false,
            saved_at timestamptz NOT NULL DEFAULT now(),
            is_correct boolean,
            auto_score numeric(6, 2),
            manual_score numeric(6, 2),
            graded_by uuid REFERENCES core.users (id),
            graded_at timestamptz,
            grade_reason varchar(500),
            PRIMARY KEY (attempt_id, position),
            CONSTRAINT fk_exam_answers_attempt_question FOREIGN KEY (attempt_id, position)
                REFERENCES exam.exam_attempt_questions (attempt_id, position),
            CONSTRAINT ck_exam_answers_scores CHECK (
                (auto_score IS NULL OR auto_score >= 0)
                AND (manual_score IS NULL OR manual_score >= 0)
            )
        );

        GRANT SELECT, INSERT ON exam.exam_attempt_questions TO xl_core;
        GRANT SELECT, INSERT, UPDATE ON exam.exam_answers TO xl_core;
        GRANT SELECT ON exam.exam_attempt_questions, exam.exam_answers TO xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE exam.exam_answers;
        DROP TABLE exam.exam_attempt_questions;
        """
    )
