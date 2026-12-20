from functools import lru_cache
from pathlib import Path

from pydantic_settings import SettingsConfigDict

from xlearn_shared.settings import BACKEND_DIR, XlSettings


class CoreSettings(XlSettings):
    """Core API + Core Worker settings, read from XL_CORE_* variables."""

    model_config = SettingsConfigDict(env_prefix="XL_CORE_")

    # Connects as role xl_core (9.9).
    db_url: str = "postgresql+psycopg://xl_core:xl_core@localhost:5432/xlearn"
    redis_url: str = "redis://localhost:6379/0"

    # --- Auth (NFR-SEC-01, 8.2) ---
    # RSA key pair for RS256 access tokens. Local: `uv run python -m xlearn_core.cli gen-keys`.
    jwt_private_key_path: Path = BACKEND_DIR / ".keys" / "jwt_private.pem"
    jwt_public_key_path: Path = BACKEND_DIR / ".keys" / "jwt_public.pem"
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_days: int = 7
    refresh_cookie_name: str = "xl_rt"
    # Path as the browser sees it: the ingress (or Vite proxy) serves the API under /api/v1.
    refresh_cookie_path: str = "/api/v1/auth"
    # Browsers accept Secure cookies on http://localhost, so this stays on in dev too.
    refresh_cookie_secure: bool = True
    login_max_failures: int = 5
    login_lock_seconds: int = 900
    bcrypt_rounds: int = 12

    # --- Safe Exam Browser (UC-10, UC-11) ---
    # The API's address as browsers see it, e.g. https://xlearn.x.internal/api/v1 (dev:
    # http://localhost:5173/api/v1). SEB hashes that full URL with its keys, and the proxy in
    # front changes host and path. Not set: the URL the request reached the Core API with.
    public_api_url: str | None = None

    # --- Certificates (UC-14) ---
    # The web app's address as browsers see it: the QR code on a certificate's PDF opens
    # {public_web_url}/certificates/verify?code=...
    public_web_url: str = "http://localhost:5173"

    # --- Object storage, S3-compatible (9.1) ---
    s3_endpoint_url: str = "http://localhost:8333"
    # Host in the URLs given to browsers; the endpoint when not set.
    s3_public_url: str | None = None
    s3_region: str = "us-east-1"
    s3_bucket: str = "xlearn"
    s3_access_key: str = "xlearn"
    s3_secret_key: str = "xlearn-secret"
    s3_url_ttl_seconds: int = 6 * 3600


@lru_cache
def get_settings() -> CoreSettings:
    return CoreSettings()
