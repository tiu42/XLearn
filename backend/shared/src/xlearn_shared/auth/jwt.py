"""Access token verification shared by both backends (10.5).

Tokens are RS256 JWTs issued by the Core API. Claims:
``sub`` user id, ``sid`` session id, ``roles`` (always includes LEARNER), ``exp``, ``iat``,
``iss`` and ``aud``.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import jwt

ISSUER = "xlearn-core"
AUDIENCE = "xlearn"
ALGORITHM = "RS256"


class InvalidTokenError(Exception):
    """The token is missing, malformed, expired or not signed by the Core API."""


@dataclass(frozen=True, slots=True)
class AccessClaims:
    user_id: uuid.UUID
    session_id: uuid.UUID
    roles: frozenset[str]


def decode_access_token(token: str, public_key_pem: str) -> AccessClaims:
    try:
        payload = jwt.decode(
            token,
            public_key_pem,
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["sub", "sid", "exp", "iat", "iss", "aud"]},
        )
        return AccessClaims(
            user_id=uuid.UUID(payload["sub"]),
            session_id=uuid.UUID(payload["sid"]),
            roles=frozenset(payload.get("roles", [])),
        )
    except (jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
        raise InvalidTokenError(str(exc)) from exc
