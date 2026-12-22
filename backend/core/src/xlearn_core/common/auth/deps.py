"""Auth guard for Core API routes (8.2): token → live session → role.

``current_user`` checks the RS256 signature and that the session has not been
revoked (logout, password change, account disabled), so a stolen access token
stops working as soon as its session is revoked.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.core import UserSession
from xlearn_core.common.db.session import get_session
from xlearn_core.modules.auth.tokens import public_key_pem
from xlearn_shared.auth.jwt import AccessClaims, InvalidTokenError, decode_access_token
from xlearn_shared.problem import ProblemError

CurrentUser = AccessClaims


def _unauthenticated(title: str = "Chưa đăng nhập") -> ProblemError:
    return ProblemError(
        401, "UNAUTHENTICATED", title, headers={"WWW-Authenticate": 'Bearer realm="xlearn"'}
    )


async def get_current_user(
    request: Request, db: Annotated[AsyncSession, Depends(get_session)]
) -> CurrentUser:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise _unauthenticated()
    try:
        claims = decode_access_token(token, public_key_pem())
    except InvalidTokenError as exc:
        raise _unauthenticated("Phiên đăng nhập đã hết hạn") from exc

    session = await db.get(UserSession, claims.session_id)
    if (
        session is None
        or session.user_id != claims.user_id
        or session.revoked_at is not None
        or session.expires_at <= datetime.now(UTC)
    ):
        raise _unauthenticated("Phiên đăng nhập đã hết hạn")
    return claims


def require_roles(*roles: str) -> Callable[..., Awaitable[CurrentUser]]:
    """Minimum role (x-roles). Admin passes every role check (2.1: technical rights); a training
    manager passes the Instructor's (22/12/2026)."""
    wanted = frozenset(roles)

    async def dependency(
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> CurrentUser:
        held = user.roles | ({"INSTRUCTOR"} if "TRAINING_MANAGER" in user.roles else set())
        if "LEARNER" in wanted or "ADMIN" in user.roles or wanted & held:
            return user
        raise ProblemError(403, "FORBIDDEN", "Bạn không có quyền thực hiện thao tác này")

    return dependency


AuthenticatedUser = Annotated[CurrentUser, Depends(get_current_user)]
