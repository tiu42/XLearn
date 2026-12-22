"""Test setup for the Core API.

Integration tests run against a separate database, xlearn_test, on the local
PostgreSQL (docker compose), migrated to head once per run, and Redis db 15.
They are skipped when PostgreSQL is not reachable. To run parts of the suite at the same time,
give each its own XL_TEST_DB and XL_TEST_REDIS_URL.
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

# --- Environment, set before any xlearn_core import reads settings ---------------
OWNER_URL = os.environ.get(
    "XL_TEST_OWNER_URL", "postgresql+psycopg://xlearn:xlearn@localhost:5432/xlearn"
)
TEST_DB = os.environ.get("XL_TEST_DB", "xlearn_test")
_owner_base = OWNER_URL.rsplit("/", 1)[0]
TEST_OWNER_URL = f"{_owner_base}/{TEST_DB}"
_host = _owner_base.split("@", 1)[1]

_keys = Path(tempfile.mkdtemp(prefix="xlearn-keys-"))
os.environ.update(
    {
        "XL_CORE_DB_URL": f"postgresql+psycopg://xl_core:xl_core@{_host}/{TEST_DB}",
        "XL_CORE_REDIS_URL": os.environ.get("XL_TEST_REDIS_URL", "redis://localhost:6379/15"),
        "XL_CORE_JWT_PRIVATE_KEY_PATH": str(_keys / "jwt_private.pem"),
        "XL_CORE_JWT_PUBLIC_KEY_PATH": str(_keys / "jwt_public.pem"),
        "XL_CORE_BCRYPT_ROUNDS": "4",
        # TestClient calls /auth/* without the /api/v1 prefix the ingress adds.
        "XL_CORE_REFRESH_COOKIE_PATH": "/auth",
        "XL_MIGRATE_DB_URL": TEST_OWNER_URL,
    }
)

if sys.platform == "win32":
    # psycopg async cannot run on the Proactor loop that TestClient would create.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import uuid  # noqa: E402

from course_world import World, make_admin  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

from xlearn_core.modules.auth import tokens  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[2]
# CASCADE also empties what references users: courses, enrollments, progress.
TABLES = (
    "core.login_events, core.user_sessions, core.user_roles, core.users, "
    "core.job_titles, core.departments, content.categories, content.tags"
)


def _write_keys() -> None:
    private_pem, public_pem = tokens.generate_key_pair()
    (_keys / "jwt_private.pem").write_bytes(private_pem)
    (_keys / "jwt_public.pem").write_bytes(public_pem)
    tokens.clear_key_cache()


@pytest.fixture(scope="session")
def owner_engine() -> Iterator[Engine]:
    """Owner connection to xlearn_test, created and migrated once per run."""
    admin = create_engine(OWNER_URL, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": TEST_DB}
            )
            if not exists:
                conn.execute(text(f"CREATE DATABASE {TEST_DB}"))
    except OperationalError as exc:
        pytest.skip(f"PostgreSQL not reachable: {exc.orig}")
    finally:
        admin.dispose()

    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "db" / "alembic.ini"))
    command.upgrade(cfg, "head")

    _write_keys()
    engine = create_engine(TEST_OWNER_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def db(owner_engine: Engine) -> Iterator[Engine]:
    """Empty tables and Redis db 15 before each test."""
    with owner_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} CASCADE"))
    import redis

    r = redis.Redis.from_url(os.environ["XL_CORE_REDIS_URL"])
    try:
        r.flushdb()
    except redis.ConnectionError as exc:
        pytest.skip(f"Redis not reachable: {exc}")
    finally:
        r.close()
    yield owner_engine


@pytest.fixture
def world(db: Engine) -> Iterator[World]:
    from fastapi.testclient import TestClient

    from xlearn_core.main import app

    with TestClient(app, base_url="https://testserver") as client:
        yield World(db, client)


@pytest.fixture
def admin(world: World) -> uuid.UUID:
    """An admin, signed in instead of the learner."""
    return make_admin(world)
