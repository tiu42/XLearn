"""Alembic environment. Migrations are hand-written SQL (op.execute), per 10.5."""

from logging.config import fileConfig

from alembic import context
from pydantic_settings import SettingsConfigDict
from sqlalchemy import create_engine, pool

from xlearn_shared.settings import XlSettings


class MigrateSettings(XlSettings):
    model_config = SettingsConfigDict(env_prefix="XL_MIGRATE_")

    db_url: str = "postgresql+psycopg://xlearn:xlearn@localhost:5432/xlearn"


config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

DB_URL = MigrateSettings().db_url


def run_migrations_offline() -> None:
    context.configure(url=DB_URL, literal_binds=True, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(DB_URL, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
