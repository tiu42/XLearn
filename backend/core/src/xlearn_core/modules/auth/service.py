"""Auth business logic (UC-01, 8.2 sequence, NFR-SEC-01)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.core import AppRole, LoginResult, User, UserStatus
from xlearn_core.modules.auth import login_lock, passwords, repository, tokens
from xlearn_core.modules.auth.schemas import Me
from xlearn_core.settings import get_settings
from xlearn_shared.problem import FieldError, ProblemError


def _invalid_credentials() -> ProblemError:
    return ProblemError(401, "INVALID_CREDENTIALS", "Email hoặc mật khẩu không đúng")


def _session_invalid() -> ProblemError:
    return ProblemError(401, "UNAUTHENTICATED", "Phiên đăng nhập đã hết hạn")


@dataclass(frozen=True, slots=True)
class ClientInfo:
    ip: str | None
    user_agent: str | None


@dataclass(frozen=True, slots=True)
class IssuedSession:
    access_token: str
    refresh_token: str
    remember_me: bool
    must_change_password: bool


def role_claims(stored: list[AppRole]) -> list[str]:
    """Every user is a Learner (7.2); stored roles add Instructor, Training manager and Admin."""
    order = [AppRole.INSTRUCTOR, AppRole.TRAINING_MANAGER, AppRole.ADMIN]
    return ["LEARNER", *(r.value for r in order if r in stored)]


async def _open_session(
    db: AsyncSession, user: User, *, remember_me: bool, client: ClientInfo
) -> IssuedSession:
    settings = get_settings()
    refresh_token, refresh_hash = tokens.new_refresh_token()
    session = await repository.create_session(
        db,
        user_id=user.id,
        refresh_token_hash=refresh_hash,
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days),
        remember_me=remember_me,
        ip=client.ip,
        user_agent=client.user_agent,
    )
    roles = role_claims(await repository.list_roles(db, user.id))
    return IssuedSession(
        access_token=tokens.issue_access_token(user.id, session.id, roles),
        refresh_token=refresh_token,
        remember_me=remember_me,
        must_change_password=user.must_change_password,
    )


async def login(
    db: AsyncSession,
    redis: Redis,
    *,
    email: str,
    password: str,
    remember_me: bool,
    client: ClientInfo,
) -> IssuedSession:
    settings = get_settings()
    email = email.strip()

    async def log(result: LoginResult, user_id: uuid.UUID | None) -> None:
        await repository.add_login_event(
            db,
            email=email,
            user_id=user_id,
            result=result,
            ip=client.ip,
            user_agent=client.user_agent,
        )
        await db.commit()

    # 2b: locked emails are refused before the password is even checked.
    locked_for = await login_lock.seconds_locked(
        redis, email, max_failures=settings.login_max_failures
    )
    if locked_for:
        await log(LoginResult.LOCKED, None)
        raise _locked(locked_for)

    user = await repository.get_user_by_email(db, email)
    # Always one bcrypt check, so response time does not reveal unknown emails.
    ok = passwords.verify_password(
        password,
        user.password_hash if user else passwords.dummy_hash(settings.bcrypt_rounds),
    )

    if user is None or not ok:
        # 2a: same answer for a wrong email and a wrong password.
        count = await login_lock.record_failure(
            redis,
            email,
            max_failures=settings.login_max_failures,
            lock_seconds=settings.login_lock_seconds,
        )
        await log(LoginResult.WRONG_CREDENTIALS, user.id if user else None)
        if count >= settings.login_max_failures:
            raise _locked(settings.login_lock_seconds)
        raise _invalid_credentials()

    if user.status != UserStatus.ACTIVE:
        # 3a: only told once the password is right, so it reveals nothing new.
        await log(LoginResult.DISABLED, user.id)
        raise ProblemError(403, "ACCOUNT_DISABLED", "Tài khoản đã bị khóa hoặc vô hiệu hóa")

    await login_lock.reset(redis, email)
    issued = await _open_session(db, user, remember_me=remember_me, client=client)
    user.last_login_at = datetime.now(UTC)
    await repository.add_login_event(
        db,
        email=email,
        user_id=user.id,
        result=LoginResult.SUCCESS,
        ip=client.ip,
        user_agent=client.user_agent,
    )
    await db.commit()
    return issued


def _locked(seconds: int) -> ProblemError:
    minutes = max(1, -(-seconds // 60))
    return ProblemError(
        429,
        "LOGIN_LOCKED",
        "Tạm khóa đăng nhập",
        detail=(
            f"Tài khoản tạm khóa do đăng nhập sai {get_settings().login_max_failures} lần. "
            f"Thử lại sau {minutes} phút hoặc liên hệ quản trị viên."
        ),
        headers={"Retry-After": str(seconds)},
    )


async def refresh(db: AsyncSession, refresh_token: str | None) -> IssuedSession:
    """Rotate the refresh token and issue a new access token."""
    if not refresh_token:
        raise _session_invalid()
    session = await repository.get_session_by_refresh_hash(
        db, tokens.hash_refresh_token(refresh_token)
    )
    now = datetime.now(UTC)
    if session is None or session.revoked_at is not None or session.expires_at <= now:
        await db.rollback()
        raise _session_invalid()
    user = await repository.get_user(db, session.user_id)
    if user is None or user.status != UserStatus.ACTIVE:
        await db.rollback()
        raise _session_invalid()

    new_token, new_hash = tokens.new_refresh_token()
    session.refresh_token_hash = new_hash
    session.expires_at = now + timedelta(days=get_settings().refresh_token_ttl_days)
    roles = role_claims(await repository.list_roles(db, user.id))
    access = tokens.issue_access_token(user.id, session.id, roles)
    await db.commit()
    return IssuedSession(
        access_token=access,
        refresh_token=new_token,
        remember_me=session.remember_me,
        must_change_password=user.must_change_password,
    )


async def logout(db: AsyncSession, session_id: uuid.UUID) -> None:
    await repository.revoke_session(db, session_id, "LOGOUT")
    await db.commit()


async def change_password(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    current_password: str,
    new_password: str,
    client: ClientInfo,
) -> IssuedSession:
    """6a: change the password, sign out everywhere, open a new session here."""
    settings = get_settings()
    user = await repository.get_user(db, user_id)
    if user is None:
        raise _session_invalid()
    if not passwords.verify_password(current_password, user.password_hash):
        raise ProblemError(
            422,
            "WRONG_CURRENT_PASSWORD",
            "Mật khẩu hiện tại không đúng",
            errors=[FieldError(field="currentPassword", code="WRONG_CURRENT_PASSWORD")],
        )
    if new_password == current_password:
        raise ProblemError(
            422,
            "WEAK_PASSWORD",
            "Mật khẩu mới chưa đạt yêu cầu",
            detail="Mật khẩu mới phải khác mật khẩu hiện tại.",
            errors=[
                FieldError(
                    field="newPassword",
                    code="SAME_AS_CURRENT",
                    message="Mật khẩu mới phải khác mật khẩu hiện tại.",
                )
            ],
        )
    passwords.ensure_acceptable(new_password, email=user.email)

    current = await repository.get_session(db, session_id)
    remember_me = bool(current and current.remember_me)

    user.password_hash = passwords.hash_password(new_password, rounds=settings.bcrypt_rounds)
    user.password_changed_at = datetime.now(UTC)
    user.must_change_password = False
    await repository.revoke_all_sessions(db, user.id, "PASSWORD_CHANGED")
    issued = await _open_session(db, user, remember_me=remember_me, client=client)
    await db.commit()
    return issued


async def get_me(db: AsyncSession, user_id: uuid.UUID) -> Me:
    user = await repository.get_user(db, user_id)
    if user is None:
        raise _session_invalid()
    roles = role_claims(await repository.list_roles(db, user.id))
    return Me(
        id=user.id,
        display_name=user.full_name,
        email=user.email,
        employee_code=user.employee_code,
        department_id=user.department_id,
        department_name=(
            await repository.get_department_name(db, user.department_id)
            if user.department_id
            else None
        ),
        job_title_id=user.job_title_id,
        roles=roles,
        # TODO(UC-15): from content.course_instructors once courses exist.
        instructor_course_ids=[],
        # TODO(UC-23, NFR-AI-08): false during an exam or when Admin turns AI off.
        ai_enabled=True,
        must_change_password=user.must_change_password,
        privacy_notice_accepted_at=user.privacy_notice_accepted_at,
    )
