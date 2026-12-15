"""Data access for the Auth module (core.users, user_roles, user_sessions, login_events)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.core import (
    AppRole,
    Department,
    LoginEvent,
    LoginResult,
    User,
    UserRole,
    UserSession,
)
from xlearn_shared.ids import uuid7


def _now() -> datetime:
    return datetime.now(UTC)


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    # email is citext: the comparison ignores case.
    return await db.scalar(select(User).where(User.email == email))


async def get_user(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await db.get(User, user_id)


async def get_department_name(db: AsyncSession, department_id: uuid.UUID) -> str | None:
    return await db.scalar(select(Department.name).where(Department.id == department_id))


async def list_roles(db: AsyncSession, user_id: uuid.UUID) -> list[AppRole]:
    rows = await db.scalars(select(UserRole.role).where(UserRole.user_id == user_id))
    return list(rows)


async def add_login_event(
    db: AsyncSession,
    *,
    email: str,
    user_id: uuid.UUID | None,
    result: LoginResult,
    ip: str | None,
    user_agent: str | None,
) -> None:
    db.add(
        LoginEvent(
            id=uuid7(),
            created_at=_now(),
            email=email,
            user_id=user_id,
            result=result,
            ip=ip,
            user_agent=user_agent,
        )
    )


async def create_session(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    refresh_token_hash: str,
    expires_at: datetime,
    remember_me: bool,
    ip: str | None,
    user_agent: str | None,
) -> UserSession:
    session = UserSession(
        id=uuid7(),
        user_id=user_id,
        refresh_token_hash=refresh_token_hash,
        expires_at=expires_at,
        remember_me=remember_me,
        ip=ip,
        user_agent=user_agent,
    )
    db.add(session)
    await db.flush()
    return session


async def get_session_by_refresh_hash(db: AsyncSession, token_hash: str) -> UserSession | None:
    # FOR UPDATE: two tabs refreshing at once must not both rotate the same token.
    return await db.scalar(
        select(UserSession).where(UserSession.refresh_token_hash == token_hash).with_for_update()
    )


async def get_session(db: AsyncSession, session_id: uuid.UUID) -> UserSession | None:
    return await db.get(UserSession, session_id)


async def revoke_session(db: AsyncSession, session_id: uuid.UUID, reason: str) -> None:
    await db.execute(
        update(UserSession)
        .where(UserSession.id == session_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=_now(), revoked_reason=reason)
    )


async def revoke_all_sessions(db: AsyncSession, user_id: uuid.UUID, reason: str) -> int:
    result = await db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=_now(), revoked_reason=reason)
    )
    return int(getattr(result, "rowcount", 0) or 0)
