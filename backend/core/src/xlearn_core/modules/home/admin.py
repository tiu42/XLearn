"""Home of the Admin space (SCR-A01): accounts, sign-ins and what administrators changed.
Nothing about training (4.4)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import Date, cast, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.core import (
    AppRole,
    Department,
    JobTitle,
    LoginEvent,
    LoginResult,
    User,
    UserGroup,
    UserRole,
    UserStatus,
)
from xlearn_core.common.db.models.learning import CertificateSettings
from xlearn_core.common.db.models.ops import AuditLog
from xlearn_core.common.due import VIETNAM, today_in_vietnam
from xlearn_core.modules.auth import login_lock
from xlearn_core.modules.home.schemas import (
    AccountFigures,
    AdminActivity,
    AdminOverview,
    LockedAccount,
    LoginDay,
)
from xlearn_core.settings import get_settings

LOGIN_DAYS = 14
ACTIVITY_SHOWN = 8
LOCKED_SHOWN = 20
# What administrators do; the training side has its own pages.
ACTIONS = ("user.", "department.", "job_title.", "user_group.", "certificate_settings.")

# Where the name of an audited row is.
_NAMES = {
    "user": (User.id, User.full_name),
    "department": (Department.id, Department.name),
    "job_title": (JobTitle.id, JobTitle.name),
    "user_group": (UserGroup.id, UserGroup.name),
}


async def get_overview(db: AsyncSession, redis: Redis) -> AdminOverview:
    layout = await db.scalar(
        select(CertificateSettings).where(CertificateSettings.is_active).limit(1)
    )
    return AdminOverview(
        accounts=await _accounts(db),
        logins=await _logins(db),
        locked=await _locked(db, redis),
        certificate_layout_set=layout is not None
        and bool(layout.company_name or layout.signer_name or layout.logo_image_id),
        activity=await _activity(db),
        generated_at=datetime.now(UTC),
    )


async def _accounts(db: AsyncSession) -> AccountFigures:
    active = User.status == UserStatus.ACTIVE
    roles = {
        role: exists().where(UserRole.user_id == User.id, UserRole.role == role) for role in AppRole
    }
    row = (
        await db.execute(
            select(
                func.count().filter(active).label("active"),
                func.count().filter(~active).label("disabled"),
                func.count()
                .filter(active, ~exists().where(UserRole.user_id == User.id))
                .label("learners_only"),
                func.count().filter(active, roles[AppRole.INSTRUCTOR]).label("instructors"),
                func.count()
                .filter(active, roles[AppRole.TRAINING_MANAGER])
                .label("training_managers"),
                func.count().filter(active, roles[AppRole.ADMIN]).label("admins"),
                func.count().filter(active, User.department_id.is_(None)).label("no_department"),
                func.count().filter(active, User.last_login_at.is_(None)).label("never_signed_in"),
            ).select_from(User)
        )
    ).one()
    return AccountFigures(**row._mapping)


async def _logins(db: AsyncSession) -> list[LoginDay]:
    today = today_in_vietnam()
    first = today - timedelta(days=LOGIN_DAYS - 1)
    day = cast(func.timezone("Asia/Ho_Chi_Minh", LoginEvent.created_at), Date)
    success = LoginEvent.result == LoginResult.SUCCESS
    rows = await db.execute(
        select(
            day,
            func.count(func.distinct(LoginEvent.user_id)).filter(success),
            func.count().filter(~success),
        )
        .where(LoginEvent.created_at >= datetime.combine(first, datetime.min.time(), VIETNAM))
        .group_by(day)
    )
    found = {d: (users, failed) for d, users, failed in rows}
    days = [first + timedelta(days=n) for n in range(LOGIN_DAYS)]
    return [
        LoginDay(day=d, users=found.get(d, (0, 0))[0], failed=found.get(d, (0, 0))[1]) for d in days
    ]


async def _locked(db: AsyncSession, redis: Redis) -> list[LockedAccount]:
    """The lock is in Redis, by email; only emails that failed lately can have one."""
    settings = get_settings()
    since = datetime.now(UTC) - timedelta(seconds=settings.login_lock_seconds)
    rows = await db.execute(
        select(User.id, User.full_name, User.email)
        .where(
            User.status == UserStatus.ACTIVE,
            User.email.in_(
                select(LoginEvent.email).where(
                    LoginEvent.created_at >= since,
                    LoginEvent.result == LoginResult.WRONG_CREDENTIALS,
                )
            ),
        )
        .order_by(User.full_name, User.id)
        .limit(LOCKED_SHOWN)
    )
    out: list[LockedAccount] = []
    try:
        for user_id, name, email in rows.all():
            left = await login_lock.seconds_locked(
                redis, email, max_failures=settings.login_max_failures
            )
            if left:
                out.append(LockedAccount(user_id=user_id, full_name=name, seconds_left=left))
    except Exception:  # noqa: BLE001 — Redis down: the rest of the page still shows
        return []
    return out


async def _activity(db: AsyncSession) -> list[AdminActivity]:
    rows = (
        await db.execute(
            select(AuditLog, User.full_name)
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .where(or_(*(AuditLog.action.startswith(p, autoescape=True) for p in ACTIONS)))
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(ACTIVITY_SHOWN)
        )
    ).all()
    wanted: dict[str, set[uuid.UUID]] = defaultdict(set)
    for log, _ in rows:
        if log.entity_id:
            wanted[log.entity_type].add(log.entity_id)
    names: dict[uuid.UUID, str] = {}
    for entity, (id_, name) in _NAMES.items():
        if wanted[entity]:
            found = await db.execute(select(id_, name).where(id_.in_(wanted[entity])))
            names |= {i: n for i, n in found}
    return [
        AdminActivity(
            id=log.id,
            at=log.created_at,
            actor_name=actor,
            action=log.action,
            entity_type=log.entity_type,
            entity_id=log.entity_id,
            subject=names.get(log.entity_id, _file(log)) if log.entity_id else None,
        )
        for log, actor in rows
    ]


def _file(log: AuditLog) -> str | None:
    name = (log.after or {}).get("fileName") if log.action == "user.import" else None
    return name if isinstance(name, str) else None
