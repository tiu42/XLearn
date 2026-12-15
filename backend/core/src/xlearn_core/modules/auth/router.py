"""Tag Auth (UC-01): thin HTTP layer over service.py. Handler names match operationId."""

from __future__ import annotations

import ipaddress
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser
from xlearn_core.common.db.session import get_session
from xlearn_core.common.redis import get_redis
from xlearn_core.modules.auth import service, tokens
from xlearn_core.modules.auth.schemas import (
    LoginRequest,
    LoginResponse,
    Me,
    PasswordChange,
    TokenResponse,
)
from xlearn_core.settings import get_settings
from xlearn_shared.problem import ProblemError

router = APIRouter(tags=["Auth"])

Db = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def _client(request: Request) -> service.ClientInfo:
    ua = request.headers.get("user-agent")
    host = request.client.host if request.client else None
    try:
        ip = str(ipaddress.ip_address(host)) if host else None
    except ValueError:
        ip = None  # e.g. a unix socket or a test client name: not an address
    return service.ClientInfo(ip=ip, user_agent=ua[:500] if ua else None)


def _set_refresh_cookie(response: Response, issued: service.IssuedSession) -> None:
    s = get_settings()
    response.set_cookie(
        s.refresh_cookie_name,
        issued.refresh_token,
        # rememberMe: persistent for the session lifetime; otherwise gone with the browser.
        max_age=s.refresh_token_ttl_days * 86400 if issued.remember_me else None,
        path=s.refresh_cookie_path,
        httponly=True,
        secure=s.refresh_cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(
        s.refresh_cookie_name,
        path=s.refresh_cookie_path,
        httponly=True,
        secure=s.refresh_cookie_secure,
        samesite="strict",
    )


@router.post("/auth/login", operation_id="login", response_model=LoginResponse)
async def login(
    body: LoginRequest, request: Request, response: Response, db: Db, redis: RedisDep
) -> LoginResponse:
    issued = await service.login(
        db,
        redis,
        email=body.email,
        password=body.password,
        remember_me=body.remember_me,
        client=_client(request),
    )
    _set_refresh_cookie(response, issued)
    return LoginResponse(
        access_token=issued.access_token,
        expires_in=get_settings().access_token_ttl_seconds,
        must_change_password=issued.must_change_password,
    )


@router.post("/auth/refresh", operation_id="refreshToken", response_model=TokenResponse)
async def refresh_token(request: Request, response: Response, db: Db) -> Any:
    try:
        issued = await service.refresh(db, request.cookies.get(get_settings().refresh_cookie_name))
    except ProblemError as exc:
        # A dead cookie is useless; drop it so the browser stops sending it.
        cleared = Response()
        _clear_refresh_cookie(cleared)
        exc.headers = {**(exc.headers or {}), "set-cookie": cleared.headers["set-cookie"]}
        raise
    _set_refresh_cookie(response, issued)
    return TokenResponse(
        access_token=issued.access_token, expires_in=get_settings().access_token_ttl_seconds
    )


@router.post("/auth/logout", operation_id="logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(user: AuthenticatedUser, db: Db) -> Response:
    await service.logout(db, user.session_id)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response)
    return response


@router.post("/me/password", operation_id="changeMyPassword", response_model=TokenResponse)
async def change_my_password(
    body: PasswordChange, user: AuthenticatedUser, request: Request, response: Response, db: Db
) -> TokenResponse:
    issued = await service.change_password(
        db,
        user_id=user.user_id,
        session_id=user.session_id,
        current_password=body.current_password,
        new_password=body.new_password,
        client=_client(request),
    )
    _set_refresh_cookie(response, issued)
    return TokenResponse(
        access_token=issued.access_token, expires_in=get_settings().access_token_ttl_seconds
    )


@router.get("/me", operation_id="getMe", response_model=Me)
async def get_me(user: AuthenticatedUser, db: Db) -> Me:
    return await service.get_me(db, user.user_id)


# Internal: public keys for the AI Service to verify access tokens (9.4). Not in the
# public OpenAPI spec; the ingress does not route /internal/*.
@router.get("/internal/jwks.json", include_in_schema=False)
async def get_jwks() -> dict[str, Any]:
    return tokens.jwks()
