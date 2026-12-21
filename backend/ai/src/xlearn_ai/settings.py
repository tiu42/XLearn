from functools import lru_cache

from pydantic_settings import SettingsConfigDict

from xlearn_shared.settings import XlSettings


class AiSettings(XlSettings):
    """AI Service + Content Worker settings, read from XL_AI_* variables."""

    model_config = SettingsConfigDict(env_prefix="XL_AI_")

    # Connects as role xl_ai, which has no access to schema exam (9.9, NFR-AI-08).
    db_url: str = "postgresql+psycopg://xl_ai:xl_ai@localhost:5432/xlearn"
    redis_url: str = "redis://localhost:6379/0"

    # --- Object storage, the same bucket as the Core API (9.1) ---
    s3_endpoint_url: str = "http://localhost:8333"
    s3_region: str = "us-east-1"
    s3_bucket: str = "xlearn"
    s3_access_key: str = "xlearn"
    s3_secret_key: str = "xlearn-secret"

    # --- Content Worker: processing videos (UC-16 2a) ---
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    # LibreOffice, for PPTX slides (UC-16 2d); PDF slides work without it.
    soffice_path: str = "soffice"


@lru_cache
def get_settings() -> AiSettings:
    return AiSettings()
