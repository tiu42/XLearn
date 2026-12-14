"""Base for each app's pydantic-settings class.

Variables follow ``XL_<GROUP>_<NAME>`` (10.6) and are read from the environment,
then from ``backend/.env`` when it exists.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/.env, found from this file: shared/src/xlearn_shared/settings.py
BACKEND_DIR = Path(__file__).resolve().parents[3]


class XlSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "local"
