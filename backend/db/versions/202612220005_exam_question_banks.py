"""A question bank of its own for an exam without a course (22/12/2026).

A bank belongs to a course or to an exam: ``bank.questions`` and ``content.topics`` get
``exam_id`` and exactly one of the two is set. An exam of a course shares its course's bank and
never owns rows; one without a course draws only from its own bank.

Exams without a course used to draw from the banks of the courses their author managed. Each one
gets a copy of what its paper takes: its fixed questions, the topics of its random rules with the
questions an exam can draw from them (APPROVED, for exams), and the topics of all those
questions. A copy has the current version only, as version 1, and usage EXAM; the paper is moved
onto the copies. Attempts already made keep the questions and versions they were given.

xl_core may delete questions and their versions: deleting a draft exam nobody took deletes its
bank (checked by the Core API).

Revision ID: 202612220005
Revises: 202612220004
Create Date: 2026-12-22
"""

import unicodedata
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from xlearn_shared.ids import uuid7

revision: str = "202612220005"
down_revision: str | Sequence[str] | None = "202612220004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE bank.questions
            ALTER COLUMN course_id DROP NOT NULL,
            ADD COLUMN exam_id uuid REFERENCES exam.exams (id),
            ADD CONSTRAINT ck_questions_one_bank CHECK (num_nonnulls(course_id, exam_id) = 1);
        CREATE INDEX ix_questions_exam_id_created_at
            ON bank.questions (exam_id, created_at DESC, id DESC) WHERE exam_id IS NOT NULL;

        ALTER TABLE content.topics
            ALTER COLUMN course_id DROP NOT NULL,
            ADD COLUMN exam_id uuid REFERENCES exam.exams (id),
            ADD CONSTRAINT ck_topics_one_bank CHECK (num_nonnulls(course_id, exam_id) = 1),
            ADD CONSTRAINT uq_topics_exam_id_name UNIQUE (exam_id, name);

        GRANT DELETE ON bank.questions, bank.question_versions TO xl_core;
        """
    )
    conn = op.get_bind()
    exams = conn.execute(sa.text("SELECT id FROM exam.exams WHERE course_id IS NULL")).scalars()
    for exam_id in list(exams):
        _copy_paper(conn, exam_id)


def _plain(name: str) -> str:
    """As the Core API compares topic names: without case, accents or extra spaces."""
    text = unicodedata.normalize("NFD", name.replace("đ", "d").replace("Đ", "D"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).casefold().split())


def _ids(conn: sa.Connection, sql: str, **values: object) -> list[uuid.UUID]:
    return list(conn.execute(sa.text(sql), values).scalars())


def _copy_paper(conn: sa.Connection, exam_id: uuid.UUID) -> None:
    fixed = _ids(conn, "SELECT question_id FROM exam.exam_questions WHERE exam_id = :e", e=exam_id)
    rule_topics = _ids(
        conn, "SELECT DISTINCT topic_id FROM exam.exam_rules WHERE exam_id = :e", e=exam_id
    )
    drawable = (
        _ids(
            conn,
            """
            SELECT DISTINCT qt.question_id FROM bank.question_topics qt
            JOIN bank.questions q ON q.id = qt.question_id
            WHERE qt.topic_id = ANY(:topics) AND q.status = 'APPROVED'
              AND q.usage IN ('EXAM', 'BOTH') AND q.current_version_id IS NOT NULL
            """,
            topics=rule_topics,
        )
        if rule_topics
        else []
    )
    questions = list(dict.fromkeys([*fixed, *drawable]))
    if not questions and not rule_topics:
        return
    their_topics = (
        _ids(
            conn,
            "SELECT DISTINCT topic_id FROM bank.question_topics WHERE question_id = ANY(:ids)",
            ids=questions,
        )
        if questions
        else []
    )
    topics = list(dict.fromkeys([*rule_topics, *their_topics]))

    # Topics, those of the rules first; kept apart by name, since two courses may have used the
    # same one: the later gets its course's title.
    new_topic: dict[uuid.UUID, uuid.UUID] = {}
    taken: set[str] = set()
    rows = conn.execute(
        sa.text(
            """
            SELECT t.id, t.name, t.description, t.position, t.created_by, t.created_at,
                   c.title
            FROM content.topics t JOIN content.courses c ON c.id = t.course_id
            WHERE t.id = ANY(:ids) ORDER BY array_position(:ids, t.id)
            """
        ),
        {"ids": topics},
    )
    for position, (old, name, description, _, created_by, created_at, course) in enumerate(rows, 1):
        if _plain(name) in taken:
            name = f"{name} ({course})"[:200]
        taken.add(_plain(name))
        new_topic[old] = uuid7()
        conn.execute(
            sa.text(
                """
                INSERT INTO content.topics
                    (id, exam_id, name, description, position, created_by, created_at)
                VALUES (:id, :exam, :name, :description, :position, :created_by, :created_at)
                """
            ),
            {
                "id": new_topic[old],
                "exam": exam_id,
                "name": name,
                "description": description,
                "position": position,
                "created_by": created_by,
                "created_at": created_at,
            },
        )

    for old in questions:
        new = uuid7()
        version = uuid7()
        values = {"new": new, "old": old, "version": version, "exam": exam_id}
        for statement in (
            """
            INSERT INTO bank.questions (id, exam_id, type, usage, status, source, difficulty,
                created_by, created_at, updated_at, retired_at)
            SELECT :new, :exam, type, 'EXAM', status, source, difficulty,
                created_by, created_at, updated_at, retired_at
            FROM bank.questions WHERE id = :old
            """,
            """
            INSERT INTO bank.question_versions (id, question_id, version_no, stem, stem_rich,
                options, accepted_answers, explanation, created_by, created_at)
            SELECT :version, :new, 1, v.stem, v.stem_rich, v.options, v.accepted_answers,
                v.explanation, v.created_by, v.created_at
            FROM bank.questions q JOIN bank.question_versions v ON v.id = q.current_version_id
            WHERE q.id = :old
            """,
            "UPDATE bank.questions SET current_version_id = :version WHERE id = :new",
            "UPDATE exam.exam_questions SET question_id = :new"
            " WHERE exam_id = :exam AND question_id = :old",
        ):
            conn.execute(sa.text(statement), values)
        for topic in conn.execute(
            sa.text("SELECT topic_id FROM bank.question_topics WHERE question_id = :old"),
            {"old": old},
        ).scalars():
            conn.execute(
                sa.text("INSERT INTO bank.question_topics (question_id, topic_id) VALUES (:q, :t)"),
                {"q": new, "t": new_topic[topic]},
            )

    for old, new in new_topic.items():
        conn.execute(
            sa.text(
                "UPDATE exam.exam_rules SET topic_id = :new"
                " WHERE exam_id = :exam AND topic_id = :old"
            ),
            {"new": new, "old": old, "exam": exam_id},
        )


def downgrade() -> None:
    conn = op.get_bind()
    owned = conn.execute(
        sa.text(
            "SELECT (SELECT count(*) FROM bank.questions WHERE exam_id IS NOT NULL)"
            " + (SELECT count(*) FROM content.topics WHERE exam_id IS NOT NULL)"
        )
    ).scalar_one()
    if owned:
        raise RuntimeError("Exams own questions or topics: they have no course to go back to")
    op.execute(
        """
        REVOKE DELETE ON bank.questions, bank.question_versions FROM xl_core;
        ALTER TABLE content.topics
            DROP CONSTRAINT uq_topics_exam_id_name,
            DROP CONSTRAINT ck_topics_one_bank,
            DROP COLUMN exam_id,
            ALTER COLUMN course_id SET NOT NULL;
        DROP INDEX bank.ix_questions_exam_id_created_at;
        ALTER TABLE bank.questions
            DROP CONSTRAINT ck_questions_one_bank,
            DROP COLUMN exam_id,
            ALTER COLUMN course_id SET NOT NULL;
        """
    )
