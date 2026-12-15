"""content + learning: what the course lists of UC-02 read (7.3, 7.5).

Only the tables UC-02 needs. Columns that point to tables not built yet are created
without their foreign key; the migration that creates the target adds it:
- courses.cover_image_id → content.media_assets
- courses.final_exam_id → exam.exams
- lessons.published_revision_id, draft_revision_id → content.lesson_revisions
- enrollments.assignment_id → learning.course_assignments

courses.search_tsv (4.8) is left out: the catalog holds hundreds of courses, so an
unaccent() match without an index is enough for now.

Grants follow 9.9: xl_core read/write, xl_ai and xl_report read only.

Revision ID: 202612150001
Revises: 202612140002
Create Date: 2026-12-15
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612150001"
down_revision: str | Sequence[str] | None = "202612140002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TYPE content.course_status AS ENUM ('DRAFT', 'PUBLISHED', 'ARCHIVED');
        CREATE TYPE content.content_status AS ENUM ('DRAFT', 'PUBLISHED', 'ARCHIVED');
        CREATE TYPE content.course_level AS ENUM ('BASIC', 'INTERMEDIATE', 'ADVANCED');
        CREATE TYPE content.self_enroll_scope AS ENUM ('COMPANY', 'DEPARTMENTS');
        CREATE TYPE content.completion_rule AS ENUM (
            'ALL_LESSONS', 'PASS_EXAM', 'ALL_LESSONS_AND_EXAM'
        );
        CREATE TYPE content.lesson_type AS ENUM ('VIDEO', 'TEXT', 'SLIDES', 'QUIZ');

        -- At most 2 levels, checked in the app (4.7).
        CREATE TABLE content.categories (
            id uuid PRIMARY KEY,
            parent_id uuid REFERENCES content.categories (id),
            name varchar(150) NOT NULL,
            slug varchar(160) NOT NULL,
            sort_order int NOT NULL DEFAULT 0,
            CONSTRAINT uq_categories_slug UNIQUE (slug)
        );
        CREATE INDEX ix_categories_parent_id ON content.categories (parent_id);

        CREATE TABLE content.tags (
            id uuid PRIMARY KEY,
            name varchar(50) NOT NULL,
            created_by uuid REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_tags_name UNIQUE (name)
        );

        CREATE TABLE content.courses (
            id uuid PRIMARY KEY,
            slug varchar(160) NOT NULL,
            title varchar(250) NOT NULL,
            short_description varchar(300),
            description text,
            cover_image_id uuid,
            category_id uuid NOT NULL REFERENCES content.categories (id),
            level content.course_level NOT NULL DEFAULT 'BASIC',
            estimated_minutes int,
            status content.course_status NOT NULL DEFAULT 'DRAFT',
            self_enroll_enabled boolean NOT NULL DEFAULT false,
            self_enroll_scope content.self_enroll_scope NOT NULL DEFAULT 'COMPANY',
            completion_rule content.completion_rule NOT NULL DEFAULT 'ALL_LESSONS',
            final_exam_id uuid,
            issues_certificate boolean NOT NULL DEFAULT false,
            certificate_validity_months smallint,
            duplicated_from_id uuid REFERENCES content.courses (id),
            has_unpublished_changes boolean NOT NULL DEFAULT false,
            published_at timestamptz,
            published_by uuid REFERENCES core.users (id),
            archived_at timestamptz,
            created_by uuid NOT NULL REFERENCES core.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_courses_slug UNIQUE (slug)
        );
        CREATE INDEX ix_courses_status_published_at ON content.courses (status, published_at);
        CREATE INDEX ix_courses_status_self_enroll_enabled
            ON content.courses (status, self_enroll_enabled);
        CREATE INDEX ix_courses_category_id ON content.courses (category_id);

        CREATE TABLE content.course_tags (
            course_id uuid NOT NULL REFERENCES content.courses (id),
            tag_id uuid NOT NULL REFERENCES content.tags (id),
            CONSTRAINT pk_course_tags PRIMARY KEY (course_id, tag_id)
        );
        CREATE INDEX ix_course_tags_tag_id ON content.course_tags (tag_id);

        CREATE TABLE content.course_departments (
            course_id uuid NOT NULL REFERENCES content.courses (id),
            department_id uuid NOT NULL REFERENCES core.departments (id),
            CONSTRAINT pk_course_departments PRIMARY KEY (course_id, department_id)
        );
        CREATE INDEX ix_course_departments_department_id
            ON content.course_departments (department_id);

        CREATE TABLE content.course_instructors (
            course_id uuid NOT NULL REFERENCES content.courses (id),
            user_id uuid NOT NULL REFERENCES core.users (id),
            is_owner boolean NOT NULL DEFAULT false,
            assigned_by uuid NOT NULL REFERENCES core.users (id),
            assigned_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT pk_course_instructors PRIMARY KEY (course_id, user_id)
        );
        CREATE INDEX ix_course_instructors_user_id ON content.course_instructors (user_id);

        CREATE TABLE content.modules (
            id uuid PRIMARY KEY,
            course_id uuid NOT NULL REFERENCES content.courses (id),
            title varchar(250) NOT NULL,
            description varchar(500),
            position int NOT NULL,
            is_default boolean NOT NULL DEFAULT false,
            copied_from_id uuid REFERENCES content.modules (id),
            status content.content_status NOT NULL DEFAULT 'DRAFT',
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_modules_course_id_position UNIQUE (course_id, position) DEFERRABLE
        );

        CREATE TABLE content.lessons (
            id uuid PRIMARY KEY,
            module_id uuid NOT NULL REFERENCES content.modules (id),
            course_id uuid NOT NULL REFERENCES content.courses (id),
            title varchar(250) NOT NULL,
            type content.lesson_type NOT NULL,
            position int NOT NULL,
            status content.content_status NOT NULL DEFAULT 'DRAFT',
            is_required boolean NOT NULL DEFAULT true,
            estimated_minutes smallint,
            prerequisite_lesson_id uuid REFERENCES content.lessons (id),
            published_revision_id uuid,
            draft_revision_id uuid,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_lessons_module_id_position UNIQUE (module_id, position) DEFERRABLE
        );
        CREATE INDEX ix_lessons_course_id_status ON content.lessons (course_id, status);

        CREATE TYPE learning.enrollment_type AS ENUM ('SELF', 'ASSIGNED');
        CREATE TYPE learning.enrollment_status AS ENUM ('ACTIVE', 'COMPLETED', 'REMOVED');
        CREATE TYPE learning.progress_status AS ENUM ('NOT_STARTED', 'IN_PROGRESS', 'COMPLETED');

        CREATE TABLE learning.enrollments (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES core.users (id),
            course_id uuid NOT NULL REFERENCES content.courses (id),
            type learning.enrollment_type NOT NULL,
            assignment_id uuid,
            status learning.enrollment_status NOT NULL DEFAULT 'ACTIVE',
            due_date date,
            progress_pct numeric(5, 2) NOT NULL DEFAULT 0,
            last_lesson_id uuid REFERENCES content.lessons (id),
            enrolled_by uuid REFERENCES core.users (id),
            enrolled_at timestamptz NOT NULL DEFAULT now(),
            last_accessed_at timestamptz,
            completed_at timestamptz,
            removed_at timestamptz,
            removed_by uuid REFERENCES core.users (id),
            removed_reason varchar(500),
            CONSTRAINT uq_enrollments_user_id_course_id UNIQUE (user_id, course_id),
            CONSTRAINT ck_enrollments_progress_pct CHECK (progress_pct BETWEEN 0 AND 100)
        );
        CREATE INDEX ix_enrollments_course_id_status ON learning.enrollments (course_id, status);
        CREATE INDEX ix_enrollments_course_id_type_due_date
            ON learning.enrollments (course_id, type, due_date);
        CREATE INDEX ix_enrollments_user_id_last_accessed_at
            ON learning.enrollments (user_id, last_accessed_at);

        CREATE TABLE learning.lesson_progress (
            user_id uuid NOT NULL REFERENCES core.users (id),
            lesson_id uuid NOT NULL REFERENCES content.lessons (id),
            enrollment_id uuid NOT NULL REFERENCES learning.enrollments (id),
            status learning.progress_status NOT NULL DEFAULT 'NOT_STARTED',
            position_ms int,
            watched_ranges int4multirange,
            watched_ms int NOT NULL DEFAULT 0,
            max_position_ms int NOT NULL DEFAULT 0,
            quiz_grade numeric(7, 2),
            completed_at timestamptz,
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT pk_lesson_progress PRIMARY KEY (user_id, lesson_id)
        );
        CREATE INDEX ix_lesson_progress_lesson_id_status
            ON learning.lesson_progress (lesson_id, status);
        CREATE INDEX ix_lesson_progress_enrollment_id
            ON learning.lesson_progress (enrollment_id);
        """
    )

    # --- Grants (9.9) ---
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE ON
            content.categories, content.tags, content.courses, content.course_tags,
            content.course_departments, content.course_instructors, content.modules,
            content.lessons, learning.enrollments, learning.lesson_progress
            TO xl_core;
        GRANT SELECT ON
            content.categories, content.tags, content.courses, content.course_tags,
            content.course_departments, content.course_instructors, content.modules,
            content.lessons, learning.enrollments, learning.lesson_progress
            TO xl_ai, xl_report;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE learning.lesson_progress;
        DROP TABLE learning.enrollments;
        DROP TYPE learning.progress_status;
        DROP TYPE learning.enrollment_status;
        DROP TYPE learning.enrollment_type;

        DROP TABLE content.lessons;
        DROP TABLE content.modules;
        DROP TABLE content.course_instructors;
        DROP TABLE content.course_departments;
        DROP TABLE content.course_tags;
        DROP TABLE content.courses;
        DROP TABLE content.tags;
        DROP TABLE content.categories;
        DROP TYPE content.lesson_type;
        DROP TYPE content.completion_rule;
        DROP TYPE content.self_enroll_scope;
        DROP TYPE content.course_level;
        DROP TYPE content.content_status;
        DROP TYPE content.course_status;
        """
    )
