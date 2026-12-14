from functools import lru_cache

from pydantic_settings import SettingsConfigDict

from xlearn_shared.settings import XlSettings


class CoreSettings(XlSettings):
    """Core API + Core Worker settings, read from XL_CORE_* variables."""

    model_config = SettingsConfigDict(env_prefix="XL_CORE_")

    # Connects as role xl_core (9.9).
    db_url: str = "postgresql+psycopg://xl_core:xl_core@localhost:5432/xlearn"
    redis_url: str = "redis://localhost:6379/0"


@lru_cache
def get_settings() -> CoreSettings:
    return CoreSettings()
