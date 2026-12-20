"""Certificates (UC-13): learning.certificates and how long an exam's certificate lasts.

Whether a course or an exam grants a certificate, and for how long, is the instructor's call
(UC-15 step 4, UC-20); one company-wide layout comes from the admin (UC-22 step 6). The
system issues one by itself when a course with issues_certificate is completed, or an exam
with issues_certificate is passed once its results are published.

Decisions of 21/12/2026 that differ from 7.5:
- certificate_status has no EXPIRED: whether a certificate has expired follows expires_at,
  like an exam's state follows its times. Only a revocation is stored.
- title keeps the course's or exam's title at issue time: renaming the course later does
  not change a certificate already given.
- exam_id beside exam_attempt_id, so an exam passed twice gives one certificate.
- settings_id and pdf_key wait for certificate_settings and the PDF (UC-14, UC-22).
- exams.certificate_validity_months (new): null = never expires, as on courses.
- Changing a course's or exam's settings never touches certificates already issued.

xl_ai gets nothing: a certificate can point at an exam result (NFR-AI-08).

Revision ID: 202612210001
Revises: 202612200003
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612210001"
down_revision: str | Sequence[str] | None = "202612200003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE exam.exams
            ADD COLUMN certificate_validity_months smallint,
            ADD CONSTRAINT ck_exams_certificate_validity_months
                CHECK (certificate_validity_months BETWEEN 1 AND 120);
        ALTER TABLE content.courses
            ADD CONSTRAINT ck_courses_certificate_validity_months
                CHECK (certificate_validity_months BETWEEN 1 AND 120);

        CREATE TYPE learning.certificate_status AS ENUM ('VALID', 'REVOKED');

        CREATE TABLE learning.certificates (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES core.users (id),
            course_id uuid REFERENCES content.courses (id),
            exam_id uuid REFERENCES exam.exams (id),
            exam_attempt_id uuid REFERENCES exam.exam_attempts (id),
            title varchar(250) NOT NULL,
            verification_code varchar(16) NOT NULL,
            status learning.certificate_status NOT NULL DEFAULT 'VALID',
            issued_at timestamptz NOT NULL DEFAULT now(),
            expires_at timestamptz,
            revoked_at timestamptz,
            revoked_by uuid REFERENCES core.users (id),
            CONSTRAINT uq_certificates_verification_code UNIQUE (verification_code),
            CONSTRAINT ck_certificates_verification_code
                CHECK (verification_code ~ '^[A-Z0-9]{16}$'),
            -- From a course, or from an attempt of an exam.
            CONSTRAINT ck_certificates_source CHECK (
                (course_id IS NULL) <> (exam_id IS NULL)
                AND (exam_id IS NULL) = (exam_attempt_id IS NULL)
            ),
            CONSTRAINT ck_certificates_expires_at CHECK (expires_at > issued_at),
            CONSTRAINT ck_certificates_revoked CHECK (
                (status = 'REVOKED') = (revoked_at IS NOT NULL)
            )
        );
        -- One valid certificate per learner and course, and per learner and exam.
        CREATE UNIQUE INDEX uq_certificates_user_id_course_id ON learning.certificates
            (user_id, course_id) WHERE status = 'VALID' AND course_id IS NOT NULL;
        CREATE UNIQUE INDEX uq_certificates_user_id_exam_id ON learning.certificates
            (user_id, exam_id) WHERE status = 'VALID' AND exam_id IS NOT NULL;
        CREATE INDEX ix_certificates_user_id_issued_at
            ON learning.certificates (user_id, issued_at);
        CREATE INDEX ix_certificates_course_id ON learning.certificates (course_id);

        GRANT SELECT, INSERT, UPDATE ON learning.certificates TO xl_core;
        GRANT SELECT ON learning.certificates TO xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE learning.certificates;
        DROP TYPE learning.certificate_status;
        ALTER TABLE content.courses DROP CONSTRAINT ck_courses_certificate_validity_months;
        ALTER TABLE exam.exams DROP COLUMN certificate_validity_months;
        """
    )
