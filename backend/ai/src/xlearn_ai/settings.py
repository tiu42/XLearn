from functools import lru_cache

from pydantic_settings import SettingsConfigDict

from xlearn_shared.settings import XlSettings


class AiSettings(XlSettings):
    """AI Service + Content Worker settings, read from XL_AI_* variables."""

    model_config = SettingsConfigDict(env_prefix="XL_AI_")

    # Connects as role xl_ai, which has no access to schema exam (9.9, NFR-AI-08).
    db_url: str = "postgresql+psycopg://xl_ai:xl_ai@localhost:5432/xlearn"
    redis_url: str = "redis://localhost:6379/0"


@lru_cache
def get_settings() -> AiSettings:
    return AiSettings()
