"""Access and refresh tokens (8.2, NFR-SEC-01).

Access token: RS256 JWT, 15 minutes, claims checked by xlearn_shared.auth.jwt.
Refresh token: 32 random bytes; only its SHA-256 is stored (user_sessions.refresh_token_hash)
and it is replaced on every refresh.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from xlearn_core.settings import get_settings
from xlearn_shared.auth.jwt import ALGORITHM, AUDIENCE, ISSUER


class KeysMissingError(RuntimeError):
    pass


def _read(path: Any) -> str:
    try:
        with open(path, encoding="ascii") as f:
            return f.read()
    except FileNotFoundError as exc:
        raise KeysMissingError(
            f"JWT key not found at {path}. Run: uv run python -m xlearn_core.cli gen-keys"
        ) from exc


@lru_cache
def private_key_pem() -> str:
    return _read(get_settings().jwt_private_key_path)


@lru_cache
def public_key_pem() -> str:
    return _read(get_settings().jwt_public_key_path)


@lru_cache
def key_id() -> str:
    return hashlib.sha256(public_key_pem().encode()).hexdigest()[:16]


def issue_access_token(user_id: uuid.UUID, session_id: uuid.UUID, roles: list[str]) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "roles": roles,
        "iat": now,
        "exp": now + timedelta(seconds=get_settings().access_token_ttl_seconds),
        "iss": ISSUER,
        "aud": AUDIENCE,
    }
    return jwt.encode(payload, private_key_pem(), algorithm=ALGORITHM, headers={"kid": key_id()})


def new_refresh_token() -> tuple[str, str]:
    """Returns (token for the cookie, hash for the database)."""
    token = secrets.token_urlsafe(32)
    return token, hash_refresh_token(token)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def jwks() -> dict[str, Any]:
    public_key = serialization.load_pem_public_key(public_key_pem().encode())
    if not isinstance(public_key, rsa.RSAPublicKey):
        raise KeysMissingError("The JWT public key is not an RSA key")
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(public_key))
    jwk.update({"kid": key_id(), "use": "sig", "alg": ALGORITHM})
    return {"keys": [jwk]}


def generate_key_pair() -> tuple[bytes, bytes]:
    """New RSA 2048 key pair as (private PEM, public PEM)."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private_pem, public_pem


def clear_key_cache() -> None:
    private_key_pem.cache_clear()
    public_key_pem.cache_clear()
    key_id.cache_clear()
