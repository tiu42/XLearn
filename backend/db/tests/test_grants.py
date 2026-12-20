"""Schema access per role (9.9). Needs the local database, migrated to head.

Skipped when PostgreSQL is not reachable, so unit runs stay offline.
"""

import pytest
from pydantic_settings import SettingsConfigDict
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from xlearn_shared.settings import XlSettings

SCHEMAS = ("core", "content", "bank", "learning", "ai", "exam", "ops")


class GrantTestSettings(XlSettings):
    model_config = SettingsConfigDict(env_prefix="XL_")

    migrate_db_url: str = "postgresql+psycopg://xlearn:xlearn@localhost:5432/xlearn"
    core_db_url: str = "postgresql+psycopg://xl_core:xl_core@localhost:5432/xlearn"
    ai_db_url: str = "postgresql+psycopg://xl_ai:xl_ai@localhost:5432/xlearn"
    report_db_url: str = "postgresql+psycopg://xl_report:xl_report@localhost:5432/xlearn"


settings = GrantTestSettings()


def _usage(url: str) -> dict[str, bool]:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT s, has_schema_privilege(s, 'USAGE')"
                    " FROM unnest(CAST(:schemas AS text[])) AS s"
                ),
                {"schemas": list(SCHEMAS)},
            )
            return {s: ok for s, ok in rows}
    except OperationalError as exc:
        pytest.skip(f"PostgreSQL not reachable: {exc.orig}")
    finally:
        engine.dispose()


def test_schemas_exist() -> None:
    usage = _usage(settings.migrate_db_url)
    assert all(usage.values()), usage


def test_core_and_report_reach_every_schema() -> None:
    for url in (settings.core_db_url, settings.report_db_url):
        usage = _usage(url)
        assert all(usage.values()), usage


def test_ai_role_cannot_reach_exam() -> None:
    usage = _usage(settings.ai_db_url)
    assert usage.pop("exam") is False
    assert all(usage.values()), usage


def test_ai_role_query_on_exam_is_denied() -> None:
    engine = create_engine(settings.ai_db_url)
    try:
        with engine.connect() as conn:
            with pytest.raises(Exception, match="permission denied for schema exam"):
                conn.execute(text("SELECT * FROM exam.anything"))
    except OperationalError as exc:
        pytest.skip(f"PostgreSQL not reachable: {exc.orig}")
    finally:
        engine.dispose()


def test_content_and_learning_privileges() -> None:
    """Core writes; AI and reports only read (9.9)."""
    sql = text(
        "SELECT t, has_table_privilege(t, 'SELECT'), has_table_privilege(t, 'INSERT, UPDATE')"
        " FROM unnest(ARRAY['content.courses', 'content.lessons', 'learning.enrollments',"
        " 'content.media_assets', 'content.slide_decks', 'content.slides', 'content.resources',"
        " 'learning.lesson_progress', 'content.topics', 'content.quizzes', 'content.quiz_slots',"
        " 'bank.questions', 'bank.question_topics', 'learning.quiz_attempts',"
        " 'learning.quiz_attempt_questions', 'content.video_checkpoints',"
        " 'learning.question_attempts']) AS t"
    )
    for url, writes in (
        (settings.core_db_url, True),
        (settings.ai_db_url, False),
        (settings.report_db_url, False),
    ):
        engine = create_engine(url)
        try:
            with engine.connect() as conn:
                for table, can_read, can_write in conn.execute(sql):
                    assert (can_read, can_write) == (True, writes), (url, table)
        except OperationalError as exc:
            pytest.skip(f"PostgreSQL not reachable: {exc.orig}")
        finally:
            engine.dispose()


def test_lesson_revisions_cannot_be_rewritten() -> None:
    """A revision never changes after it is created (7.3); only published_at is stamped."""
    sql = text(
        "SELECT has_column_privilege(t, 'body', 'UPDATE'),"
        " has_column_privilege(t, 'published_at', 'UPDATE')"
        " FROM (VALUES ('content.lesson_revisions')) AS v (t)"
    )
    engine = create_engine(settings.core_db_url)
    try:
        with engine.connect() as conn:
            assert tuple(conn.execute(sql).one()) == (False, True)
    except OperationalError as exc:
        pytest.skip(f"PostgreSQL not reachable: {exc.orig}")
    finally:
        engine.dispose()


def test_question_versions_cannot_be_rewritten() -> None:
    """Editing a question adds a version; attempts keep the one they were given (UC-19 5a)."""
    sql = text(
        "SELECT has_table_privilege(t, 'SELECT, INSERT'), has_table_privilege(t, 'UPDATE')"
        " FROM (VALUES ('bank.question_versions')) AS v (t)"
    )
    engine = create_engine(settings.core_db_url)
    try:
        with engine.connect() as conn:
            assert tuple(conn.execute(sql).one()) == (True, False)
    except OperationalError as exc:
        pytest.skip(f"PostgreSQL not reachable: {exc.orig}")
    finally:
        engine.dispose()


def test_exam_privileges() -> None:
    """Core writes, reports read; the AI role cannot reach schema exam at all (NFR-AI-08)."""
    sql = text(
        "SELECT t, has_table_privilege(t, 'SELECT'), has_table_privilege(t, 'INSERT, UPDATE')"
        " FROM unnest(ARRAY['exam.exams', 'exam.exam_questions', 'exam.exam_rules',"
        " 'exam.exam_assignees', 'exam.exam_overrides', 'exam.exam_attempts']) AS t"
    )
    for url, writes in ((settings.core_db_url, True), (settings.report_db_url, False)):
        engine = create_engine(url)
        try:
            with engine.connect() as conn:
                for table, can_read, can_write in conn.execute(sql):
                    assert (can_read, can_write) == (True, writes), (url, table)
        except OperationalError as exc:
            pytest.skip(f"PostgreSQL not reachable: {exc.orig}")
        finally:
            engine.dispose()

    engine = create_engine(settings.ai_db_url)
    try:
        with engine.connect() as conn:
            with pytest.raises(Exception, match="permission denied for schema exam"):
                conn.execute(text("SELECT count(*) FROM exam.exams"))
    except OperationalError as exc:
        pytest.skip(f"PostgreSQL not reachable: {exc.orig}")
    finally:
        engine.dispose()
